"""Multi-attribute DMX acceptance model with packet capture only.

There is no physical arm option and no serial/socket handle in this module.
"""
from dataclasses import dataclass
from threading import Event, Lock, Thread
import time

from capacity import valid_universe
from fixture_intelligence import validate_profile
from network_preview import SimulatedReceivers
from output_transport import RoutedOutput, enttec_packet


@dataclass(frozen=True)
class PatchEntry:
    name: str
    universe: int
    address: int
    group: str
    profile: dict
    safe_slots: tuple
    movement_limits: dict
    channel_limits: dict


class OutputPlan:
    def __init__(self, entries):
        self._fixtures={}
        safe={}
        occupied={}
        for item in entries:
            profile=validate_profile(item.profile)
            channels=profile["channels"]
            width=profile["footprint"]
            if (not item.name or item.name in self._fixtures or not item.group
                    or not valid_universe(item.universe)
                    or type(item.address) is not int or not 1<=item.address<=513-width):
                raise ValueError("Invalid fixture name, group, universe or address")
            if len(item.safe_slots)!=width or any(type(v) is not int or not 0<=v<=255 for v in item.safe_slots):
                raise ValueError("Explicit fixture-safe value required for every slot")
            combined={axis for axis in ("Dimmer","Pan","Tilt") if axis+"Fine" in channels}
            movement=dict(item.movement_limits)
            limits=dict(item.channel_limits)
            axes={axis for axis in ("Pan","Tilt") if axis in channels}
            guarded=set(channels)&{"Shutter","Strobe"}
            if set(movement)!=axes or set(limits)!=guarded:
                raise ValueError("Every patched movement axis, shutter and strobe requires an explicit allowed range")
            for axis,bounds in (movement|limits).items():
                maximum=65535 if axis in combined else 255
                if (not isinstance(bounds,(list,tuple)) or len(bounds)!=2
                        or any(type(v) is not int for v in bounds) or not 0<=bounds[0]<=bounds[1]<=maximum):
                    raise ValueError("Invalid allowed range")
                level=item.safe_slots[channels[axis]-1]
                if axis in combined:
                    level=level*256+item.safe_slots[channels[axis+"Fine"]-1]
                if not bounds[0]<=level<=bounds[1]:
                    raise ValueError("Safe value is outside the verified range")
            slots=set(range(item.address,item.address+width))
            used=occupied.setdefault(item.universe,set())
            if used & slots:
                raise ValueError("Fixture footprints overlap")
            used.update(slots)
            frame=safe.setdefault(item.universe,bytearray(512))
            offset=item.address-1
            frame[offset:offset+width]=bytes(item.safe_slots)
            verified_limits={key:tuple(bounds) for key,bounds in (movement|limits).items()}
            self._fixtures[item.name]=(item.universe,offset,channels,combined,verified_limits,item.group)
        if not safe:
            raise ValueError("A simulation patch must have at least one fixture")
        self._safe={u:bytes(frame) for u,frame in safe.items()}

    def safe_frames(self):
        return dict(self._safe)

    def check(self, name, key, value):
        """The same refusals as encode() for one value, without building any frame."""
        _universe,_offset,channels,combined,limits,_group=self._fixtures[name]
        if key not in channels or key in {axis+"Fine" for axis in combined} or type(value) is not int:
            raise ValueError("Use a declared 8-bit or combined 16-bit fixture attribute")
        low,high=limits.get(key,(0,65535 if key in combined else 255))
        if not low<=value<=high:
            raise ValueError(f"{key} outside the verified range")

    def encode(self, levels, group_masters=None):
        group_masters=group_masters or {}
        if set(levels)-self._fixtures.keys() or any(type(v) is not int or not 0<=v<=100
                                                   for v in group_masters.values()):
            raise ValueError("Unknown fixture or invalid group master")
        frames={u:bytearray(frame) for u,frame in self._safe.items()}
        for name,attributes in levels.items():
            universe,offset,channels,combined,limits,group=self._fixtures[name]
            fine={axis+"Fine" for axis in combined}
            for key,value in attributes.items():
                if key not in channels or key in fine or type(value) is not int:
                    raise ValueError("Use a declared 8-bit or combined 16-bit fixture attribute")
                low,high=limits.get(key,(0,65535 if key in combined else 255))
                if not low<=value<=high:
                    raise ValueError(f"{key} outside the verified range")
                if key=="Dimmer":
                    value=round(value*group_masters.get(group,100)/100)
                frames[universe][offset+channels[key]-1]=value>>8 if key in combined else value
                if key in combined:
                    frames[universe][offset+channels[key+"Fine"]-1]=value & 255
        return {u:bytes(frame) for u,frame in frames.items()}


class SimulatedOutput:
    """Scheduled packet exercise with a single-use arm, safe states and watchdog."""
    def __init__(self,plan,refresh_hz=25,watchdog=.5,*,clock=None):
        if not 5<=refresh_hz<=40 or not .1<=watchdog<=5:
            raise ValueError("Unsupported simulation timing")
        self.plan=plan
        self.interval=1/refresh_hz
        self.watchdog=watchdog
        # The heartbeat is stamped with time.monotonic. Frames are paced and measured with perf_counter: on Windows
        # monotonic moves in steps of 16 ms, so frames came alternately 31 and 47 ms apart.
        self._clock=clock or time.monotonic
        self._pace=clock or time.perf_counter
        self.receivers=SimulatedReceivers()
        self.usb_packets={}
        self._lock=Lock()
        self._wake=Event()
        self._stop=Event()
        self._thread=None
        self._last=None
        self._safe_pending=True
        self._blackout_latched=True
        self.fault=None
        self.frames_sent=0
        from output_stats import FrameTiming
        self.timing=FrameTiming(self.interval,clock=self._pace)

    def arm(self,*,confirm_simulated=False):
        with self._lock:
            if confirm_simulated is not True or self._thread is not None or self._stop.is_set():
                raise RuntimeError("Explicit confirmation and a fresh simulation session required")
            self._last=self._clock(),self.plan.safe_frames()
            self._thread=Thread(target=self._run,daemon=True,name="Pulse packet acceptance")
            self._thread.start()

    def submit(self,levels,group_masters=None):
        self.submit_frames(self.plan.encode(levels,group_masters))

    def submit_frames(self,frames):
        """Frames for every universe of the plan, made by it (Installation.frames)."""
        with self._lock:
            if self._thread is None or self._stop.is_set() or self.fault:
                raise RuntimeError("Simulation is not armed")
            self._last=self._clock(),self.plan.safe_frames() if self._blackout_latched else frames

    def keepalive(self):
        """The Tk thread is busy but alive (a long redraw such as a theme change): refresh the
        heartbeat with the frame already being sent, so the watchdog does not black the rig out."""
        with self._lock:
            if self._thread is not None and not self._stop.is_set() and not self.fault:
                self._last=self._clock(),self._last[1]

    def blackout(self):
        with self._lock:
            if self._last is not None:
                self._last=self._last[0],self.plan.safe_frames()
                self._blackout_latched=True
                self._safe_pending=True
                self._wake.set()

    def release_blackout(self,*,confirm_simulated=False):
        with self._lock:
            if (not confirm_simulated or self._thread is None or self._stop.is_set()
                    or self.fault):
                raise RuntimeError("Explicit confirmation and an armed simulation required")
            self._blackout_latched=False

    def _emit(self,frames):
        for protocol in ("Art-Net","sACN"):
            routes={u:(protocol,"192.0.2.1") for u in frames}
            RoutedOutput(self.receivers,routes).send(frames)
        self.usb_packets={u:enttec_packet(frame) for u,frame in frames.items()}
        self.frames_sent+=1

    def _emit_last(self,frames):
        """The safe frame at the very end."""
        self._emit(frames)

    def _run(self):
        # Frames are paced against a fixed schedule (not "interval after the last write"), so time
        # spent writing or waiting for the interpreter does not slow the refresh rate down.
        import output_scheduling
        self.thread_priority=output_scheduling.boost_output_thread()
        next_at=self._pace()
        early=False
        try:
            while not self._stop.is_set():
                with self._lock:
                    self._wake.clear()
                    stamp,frames=self._last
                    if self._safe_pending:
                        frames=self.plan.safe_frames()
                        self._safe_pending=False
                if self._clock()-stamp>self.watchdog:
                    raise TimeoutError("Simulation heartbeat expired")
                self._emit(frames)
                self.timing.record(routes=frames)
                # A blackout wakes the loop to send the safe frame at once. That extra frame must not
                # use up the next scheduled slot: the schedule stays where it was, so the frame after
                # it is not ~75 ms late (found by the service rehearsal: one late frame per blackout).
                if not early:
                    next_at+=self.interval
                delay=next_at-self._pace()
                if delay< -self.interval:
                    next_at=self._pace()      # fell more than a frame behind: resynchronise, do not burst
                    delay=0
                early=self._wake.wait(max(0,delay))
        except (OSError,ValueError,TimeoutError) as exc:
            self.fault=str(exc)
        finally:
            try:
                self._emit_last(self.plan.safe_frames())
            except (OSError,ValueError) as exc:
                self.fault=f"{self.fault or 'Stopped'} · safe state delivery failed: {exc}"
            self._stop.set()

    def close(self):
        with self._lock:
            self._stop.set()
            self._wake.set()
            thread=self._thread
        if thread is not None:
            thread.join()
