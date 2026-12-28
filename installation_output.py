"""Locally authorized, explicitly armed output for a documented installation."""
import time
from threading import Lock

import fixture_pixels
from commissioning import MANUAL_ATTRIBUTES

# Strobe is transmitted only when a fixture's review explicitly lists it; its range must
# then sit inside the review's strobe channel limit (checked by the output plan).
# Service slots (reset, lamp, macros) stay protected at their reviewed safe values.
TRANSMITTABLE_ATTRIBUTES = MANUAL_ATTRIBUTES | {"Strobe"} | set(fixture_pixels.COLOURS)


def transmittable(name,channels):
    """May this channel be sent? Only documented functions and segments; never one that is calculated, or has another name."""
    return channels.get(name,0)!=0 and (name in TRANSMITTABLE_ATTRIBUTES or fixture_pixels.is_colour(name) or fixture_pixels.may_send(name,channels))
from hardware_drivers import USB_DRIVERS
import network_route
import vector_look
import output_lanes
from network_lines import NetworkLine
from playback_mix import mix_levels
from production_preview import OutputPlan, PatchEntry, SimulatedOutput


class Installation:
    def __init__(self, patch, config):
        if patch.simulation_only:
            raise ValueError("Virtual shows cannot drive the installation")
        from rdm_import import mapping_problems
        unconfirmed=mapping_problems(patch)
        if unconfirmed:
            raise ValueError("Confirm the channel mapping of imported RDM fixtures before physical control:\n"
                             +"\n".join(unconfirmed[:8])+("\n…" if len(unconfirmed)>8 else ""))
        self.patch=patch
        self.config=config
        self.entries={}
        self.allowed={}
        # Reviews saved before safe-frame evidence was recorded are still accepted (show
        # compatibility), but their values were typed without sources: the console says so.
        self.unreviewed=[record["entry"]["name"] for record in config["fixtures"]
                         if record.get("safe_review") is None and isinstance(record.get("entry"),dict)]
        for record in config["fixtures"]:
            entry=PatchEntry(**record["entry"])
            fixture=patch.fixtures.get(entry.name)
            if (not fixture or entry.name in self.entries
                    or (fixture.universe,fixture.address,fixture.footprint,fixture.channels,fixture.group)
                    !=(entry.universe,entry.address,entry.profile["footprint"],entry.profile["channels"],entry.group)):
                raise ValueError("Each reviewed fixture must exactly match the current patch")
            chart=record.get("chart")
            if (entry.profile.get("preview_only") or entry.profile.get("manufacturer") in
                    (None,"Unknown","Simulation only") or not isinstance(chart,str) or not chart.strip()):
                raise ValueError("A documented manufacturer personality is required")
            ranges=record["ranges"]
            calculated=not fixture.channels["Dimmer"]
            if (not ranges or any(not transmittable(key,fixture.channels) for key in ranges)
                    or ("Dimmer" not in ranges and not calculated)):
                raise ValueError("Review the dimmer and transmitted attributes. Service slots are protected.")
            if "Strobe" in ranges and ("Strobe" not in entry.channel_limits
                                       or not entry.channel_limits["Strobe"][0]<=ranges["Strobe"][0]
                                       <=ranges["Strobe"][1]<=entry.channel_limits["Strobe"][1]):
                raise ValueError("Strobe needs a reviewed range inside the fixture's strobe limit")
            channels=fixture.channels
            from safe_frame import check_review
            if len(entry.safe_slots)!=fixture.footprint:
                raise ValueError(f"{entry.name}: the safe frame needs one value per slot")
            check_review(record.get("safe_review"),list(entry.safe_slots),entry.name)
            if calculated:                      # no dimmer to hold at zero: every colour must rest at zero instead
                lit=[key for key,offset in channels.items() if offset and (fixture_pixels.is_colour(key) or fixture_pixels.may_send(key,channels))]
                if any(entry.safe_slots[channels[key]-1] for key in lit):
                    raise ValueError("Every safe frame must have its colours at zero")
                if set(lit)-set(ranges):
                    raise ValueError("Review every colour: a fixture without a dimmer goes dark through its colours")
            elif entry.safe_slots[channels["Dimmer"]-1] or (
                    "DimmerFine" in channels and entry.safe_slots[channels["DimmerFine"]-1]):
                raise ValueError("Every safe frame must have zero dimmer")
            self.entries[entry.name]=entry
            self.allowed[entry.name]=ranges
        if set(self.entries)!=patch.fixtures.keys():
            raise ValueError("Review every fixture in the installed patch")
        self.plan=OutputPlan(self.entries.values())
        for name,ranges in self.allowed.items():
            for channel,bounds in ranges.items():
                if (not isinstance(bounds,list) or len(bounds)!=2 or
                        any(type(n) is not int for n in bounds) or bounds[0]>bounds[1]):
                    raise ValueError("Enter explicit bounds for transmitted attributes")
                for value in bounds:
                    self.plan.check(name,channel,value)
        self.composed={name for name in self.allowed if fixture_pixels.layout(patch.fixtures[name].channels) is not None}
        self.signature=self.patch_signature(patch)
        self._held=(list(patch.fixtures),list(patch.fixtures.values()))
        self._writers=self._compile()
        self._many=None
        self.routes=config["routes"]
        universes=set(self.plan.safe_frames())
        if set(self.routes)!={str(universe) for universe in universes}:
            raise ValueError("Configure exactly one output route for each patched universe")
        usb_ports=[]
        for route in self.routes.values():
            driver = USB_DRIVERS.get(route["protocol"])
            if driver:
                usb_ports.append(driver.endpoint(route))
            else:
                network_route.check(route)
        if len(usb_ports)!=len(set(usb_ports)):
            raise ValueError("A single-port USB interface cannot be assigned to multiple universes")

    def unchanged(self,patch):
        """Quick look, for every frame: the same fixtures as reviewed? (A changed fixture is always a new object.)"""
        return patch is self.patch and list(patch.fixtures)==self._held[0] and list(patch.fixtures.values())==self._held[1]

    def _compile(self):
        """How each fixture's values become bytes, worked out once. See frames()."""
        from operator import itemgetter
        writers=[]
        for name,ranges in self.allowed.items():
            entry,channels=self.entries[name],self.patch.fixtures[name].channels
            real={offset:key for key,offset in channels.items() if offset}
            first,size,home=entry.address-1,entry.profile["footprint"],entry.safe_slots
            wide={a for a in ("Pan","Tilt","Dimmer") if a+"Fine" in channels}
            full=all(tuple(b)==(0,65535 if a in wide else 255) for a,b in ranges.items())
            sent=set(ranges)|{a+"Fine" for a in ranges if a in wide}
            keys=[real.get(slot) for slot in range(1,size+1)]
            if full and size>1 and all(keys):               # every byte is a value as it is: copied in one step
                rest=tuple((first+slot,home[slot]) for slot,key in enumerate(keys) if key not in sent)
                dims=tuple(first+channels[k]-1 for k in ("Dimmer","DimmerFine") if channels.get(k) and k in sent)
                writers.append((name,entry.universe,first,first+size,itemgetter(*keys),dims,rest,name in self.composed,channels))
            else:
                steps=tuple((a,first+channels[a]-1,first+channels[a+"Fine"]-1 if a in wide else None,*b) for a,b in ranges.items())
                writers.append((name,entry.universe,None,None,None,None,steps,name in self.composed,channels))
        return writers

    def frames(self,app):
        """plan.encode(self.snapshot(app, clamp=True)) without the steps between: the same bytes, several times faster.

        Every value is kept inside the reviewed range, and channels without one keep their home value."""
        elapsed=time.monotonic()-getattr(app,"effect_start",time.monotonic())
        if vector_look.usable(app,len(self.allowed)):        # a large rig: all lights of a kind at once, the same bytes
            self.prepare(app)
            self._many.look.work_out(app,elapsed)
            return self._many.frames()
        return self.frames_one_by_one(app,elapsed)

    def prepare(self,app):
        """The tables for a large rig (50 ms with 8,192 lights). Output asks for them before it starts, so that no frame waits for them."""
        if self._many is None and vector_look.usable(app,len(self.allowed)):
            self._many=vector_look.Writer(vector_look.Look(self.patch),self.entries,self.allowed,self.plan.safe_frames())

    def frames_one_by_one(self,app,elapsed):
        from lighting_state import resolve_app
        intensities=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,app.master.get())
        resolved=resolve_app(app,intensities,elapsed,names=self.allowed)
        frames={u:bytearray(f) for u,f in self.plan.safe_frames().items()}
        for name,universe,first,end,values_of,dims,rest,composed,channels in self._writers:
            values,level,_changed=resolved[name]
            if composed:
                values=fixture_pixels.physical(values,level,channels)
            frame=frames[universe]
            if values_of is not None:
                frame[first:end]=bytes(values_of(values))
                for at in dims:
                    frame[at]=level
                for at,value in rest:
                    frame[at]=value
                continue
            for attribute,at,fine,low,high in rest:
                value=level if attribute=="Dimmer" else values[attribute]
                if fine is not None:
                    value=level*257 if attribute=="Dimmer" else value*256+values[attribute+"Fine"]
                value=low if value<low else high if value>high else value
                if fine is None:
                    frame[at]=value
                else:
                    frame[at],frame[fine]=value>>8,value&255
        return {u:bytes(f) for u,f in frames.items()}

    @staticmethod
    def patch_signature(patch):
        return tuple((name,f.universe,f.address,f.footprint,f.group,tuple(sorted(f.channels.items())))
                     for name,f in patch.fixtures.items())

    def snapshot(self,app,clamp=False):
        if (app.patch is not self.patch or app.patch.simulation_only
                or self.patch_signature(app.patch)!=self.signature):
            raise ValueError("The reviewed patch changed")
        intensities=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,app.master.get())
        # The authoritative resolved state (programmer, playback, movement, intensity/colour
        # effects, live Pixel Map): the same values the Visualizer draws.
        from lighting_state import resolve_app
        elapsed=time.monotonic()-getattr(app,"effect_start",time.monotonic())
        resolved=resolve_app(app,intensities,elapsed,names=list(self.allowed))
        result={}
        for name,ranges in self.allowed.items():
            values,intensity,changed=resolved[name]
            result[name]={}
            if name in self.composed:
                values=fixture_pixels.physical(values,intensity,app.patch.fixtures[name].channels)
            for attribute,(low,high) in ranges.items():
                level=values[attribute]
                if attribute=="Dimmer":
                    level=intensity
                fine=attribute+"Fine"
                if attribute in ("Pan","Tilt","Dimmer") and fine in values:
                    if attribute=="Dimmer":
                        # Playback mix represents intensity at 8-bit resolution.
                        level*=257
                    else:
                        level=level*256+values[fine]
                if attribute in changed or clamp:
                    # Effects (and live control, where the reviewed range is a soft limit) move
                    # within the reviewed envelope; they never leave it.
                    level=max(low,min(high,level))
                elif not low<=level<=high:
                    raise ValueError(f"{name}: {attribute} is outside the reviewed range")
                result[name][attribute]=level
        return result


class Line:
    """One way out: a USB interface with its universe, or a network node with all of its universes."""

    def __init__(self, name, title, universes, writer, handle=None):
        self.name, self.title, self.universes, self.writer, self.handle = name, title, tuple(universes), writer, handle
        self.lost = ""                                      # why it is not sending now
        self.dark = False                                   # back after a fault: the home frame until the operator releases it
        self.frames = self.errors = self.returns = 0
        self.last_error, self.last_error_at, self.last_sent = "", None, None
        self.slowest = self.usual = 0.0                     # seconds one frame takes to hand over: the most, and lately
        self.began = None                                   # the first frame of this line
        self.per_second = (0.0, 0.0, 0.0)                   # frames, packets and bytes, over the last second
        self._mark = None
        self.last = {}                                      # {universe: frame} as handed over last, by a sender of its own

    def carried(self):
        """(packets, bytes, packets the system could not take at once) so far. A USB frame is one packet of 518 bytes."""
        network = getattr(self.writer, "octets", None)
        return (self.frames, self.frames * 518, 0) if network is None else (self.writer.packets, network, self.writer.waited)

    def sent(self, began, ended):
        took = ended - began
        self.frames += 1
        if self._mark is None:
            self.began, self._mark = began, (began, 0, 0, 0)
        if ended - self._mark[0] >= 1:
            packets, octets, _waited = self.carried()
            since, was = ended - self._mark[0], self._mark
            self.per_second = (self.frames - was[1]) / since, (packets - was[2]) / since, (octets - was[3]) / since
            self._mark = ended, self.frames, packets, octets
        self.last_sent = ended
        self.usual = took if not self.usual else self.usual + (took - self.usual) * .05
        if took > self.slowest:
            self.slowest = took

    def failed(self, words):
        self.errors += 1
        self.last_error, self.last_error_at = words, time.time()

    def report(self, now=None):
        """For the Hardware page: what this one line does, whatever the others do."""
        now = time.perf_counter() if now is None else now
        packets, octets, waited = self.carried()
        quiet = self.last_sent is None or now - self.last_sent > 1.5
        rate = (0.0, 0.0, 0.0) if quiet else self.per_second
        state = "Not sending" if self.lost else "Held dark" if self.dark else "Sending" if self.frames else "Starting"
        return {"title": self.title, "universes": self.universes, "state": state, "why": self.lost, "frames": self.frames, "errors": self.errors, "returns": self.returns,
                "last_error": self.last_error, "last_error_at": self.last_error_at, "usual_ms": round(self.usual * 1000, 2), "slowest_ms": round(self.slowest * 1000, 2),
                "packets": packets, "bytes": octets, "waited": waited, "frames_a_second": round(rate[0], 1), "packets_a_second": round(rate[1]),
                "kilobits_a_second": round(rate[2] * 8 / 1000), "silent_s": None if self.last_sent is None else round(now - self.last_sent, 1)}


class InstallationOutput(SimulatedOutput):
    """Sends the frames to every line.

    ``independent``: with two or more lines, one that fails is taken out and the others go on. It may come back with
    ``bring_back``, and is then held at the home frame (dark) until ``release_lines``. Without it, or when the last line
    fails, any failure stops the output in blackout, as it always did."""

    def __init__(self,installation,watchdog=.5,independent=False):
        super().__init__(installation.plan,watchdog=watchdog)
        self._written = {}
        self.lanes = []                                     # senders of their own, while output runs (output_lanes)
        self.route_protocols = sorted({route["protocol"] for route in installation.routes.values()})
        self.usb={}
        self.ports=[]
        self.lines=[]
        self._line_lock=Lock()
        routes={}
        try:
            for universe,route in installation.routes.items():
                driver = USB_DRIVERS.get(route["protocol"])
                if driver:
                    line = Line(f"U{universe}",f"{route['protocol']} (universe {universe})",(int(universe),),None)
                    self.lines.append(line)
                    try:
                        writer, handle = driver.open(route, int(universe))
                    except (OSError, ValueError) as exc:
                        if not independent or len(installation.routes)<2:
                            raise
                        line.lost = str(exc) or type(exc).__name__          # the others can start; this one is tried again
                        line.failed(line.lost)
                        continue
                    self.ports.append(handle)
                    self.usb[int(universe)] = writer
                    line.writer, line.handle = writer, handle
                else:
                    routes[int(universe)]=route
            if routes:
                from network_dmx import persistent_cid
                cid=persistent_cid() if any(route["protocol"]=="sACN" for route in routes.values()) else None
                ways={}
                for universe,route in routes.items():
                    ways.setdefault(network_route.way(route),[]).append(universe)
                for mine in ways.values():
                    route=routes[mine[0]]
                    line=Line("Network" if len(ways)==1 else network_route.words(route),
                              f"{network_route.words(route)} ({len(mine)} universe{'s' if len(mine)!=1 else ''})",mine,None)
                    self.lines.append(line)
                    try:
                        line.writer=line.handle=NetworkLine(route,mine,cid)
                    except OSError as exc:
                        if not independent:
                            raise
                        line.lost=str(exc) or type(exc).__name__
                        line.failed(line.lost)
                        line.away=route,mine,cid
            if all(line.lost for line in self.lines):
                raise OSError(" | ".join(line.lost for line in self.lines))
        except BaseException:
            try:
                self.close()
            except OSError:
                pass
            raise
        self.independent=bool(independent) and len(self.lines)>1
        self._home=self.plan.safe_frames()

    @property
    def last_written_frames(self):
        """{universe: frame} as it was handed over last, without the lines that are away."""
        if not self.lanes:
            return self._written
        return {universe: frame for line in self.lines if not line.lost for universe, frame in line.last.items()}

    @last_written_frames.setter
    def last_written_frames(self, frames):
        self._written = frames

    def arm(self,*,confirm_simulated=False):
        """With two or more ways out that can hang separately, each gets a sender of its own: see output_lanes."""
        if self.independent and self._thread is None and not self.lanes:
            groups = output_lanes.groups(self.lines)
            if len(groups) > 1:
                self.lanes = [output_lanes.Lane(self, lines) for lines in groups]
        try:
            super().arm(confirm_simulated=confirm_simulated)
        except BaseException:
            output_lanes.stop(self.lanes)
            self.lanes = []
            raise

    def _give_up(self,line,words):
        """This line is out until bring_back opens it again."""
        line.failed(words)
        timing=getattr(self,"timing",None)
        if timing is not None:
            timing.error(line.name,words)
            timing.line_away(line.name)
        if self.independent:
            line.lost=words

    def _hand_over(self,line,frames,lane=None):
        """One line, now. Returns what was sent; OSError when it failed (it is out by then)."""
        mine=self._home if line.dark else frames
        began=time.perf_counter()
        try:
            line.writer.send(mine)
        except Exception as exc:
            if lane is not None and lane.given_up:              # it hung, was given up, and only now came back: nothing counts any more
                return {}
            if not isinstance(exc,OSError):
                if lane is None:
                    raise
                exc=OSError(f"{type(exc).__name__}: {exc}")     # nobody would hear it in a sender's thread
            self._give_up(line,str(exc) or type(exc).__name__)
            raise exc
        if lane is not None and lane.given_up:
            return {}
        ended=time.perf_counter()
        line.sent(began,ended)
        if lane is not None:
            self.timing.line(line.name,ended)
            line.last={universe:mine[universe] for universe in line.universes}
        return {universe:mine[universe] for universe in line.universes}

    def _emit(self,frames):
        if self.lanes:
            return self._emit_to_lanes(frames)
        errors,sent=[],{}
        for line in self.lines:
            if line.lost:
                continue
            try:
                sent.update(self._hand_over(line,frames))
            except OSError as exc:
                errors.append(str(exc))
        if errors and (not self.independent or not sent):
            raise OSError(" | ".join(errors))
        if not sent:
            raise OSError(" | ".join(line.lost for line in self.lines) or "No line is left")
        self.last_written_frames = sent
        self.frames_sent+=1

    def _emit_to_lanes(self,frames):
        """Lay the frame out for every sender and go on: nothing here waits for an interface."""
        now=time.perf_counter()
        for lane in list(self.lanes):
            if lane.hangs(now):
                lane.given_up=True
                for line in lane.lines:
                    if not line.lost:
                        self._give_up(line,f"The interface did not answer for {output_lanes.HUNG_SECONDS:g} s")
            lane.post(frames)
        if all(line.lost for line in self.lines):
            raise OSError(" | ".join(line.lost for line in self.lines))
        self.frames_sent+=1

    def _emit_last(self,frames):
        if not self.lanes:
            return self._emit(frames)
        for lane in self.lanes:
            lane.post(frames)
        waiting=output_lanes.settle(self.lanes,output_lanes.LAST_FRAME_SECONDS)
        if waiting:
            raise OSError("no answer from "+", ".join(line.title for lane in waiting for line in lane.lines if not line.lost))
        if all(line.lost for line in self.lines):
            raise OSError(" | ".join(line.lost for line in self.lines))

    def _new_lane(self,line):
        """The sender of this line hung: a new one, because the old thread may never come back."""
        for at,lane in enumerate(self.lanes):
            if line in lane.lines and lane.given_up:
                self.lanes[at]=output_lanes.Lane(self,lane.lines)

    def _close_port(self,handle):
        """Closing a port that hangs can hang too. It is tried beside the program; OSError while it is still busy."""
        if not output_lanes.finish(handle.close,output_lanes.CLOSE_SECONDS):
            raise OSError("The interface still hangs. Unplug it and plug it in again")

    # ----- lines that failed (called from outside the output thread) -----
    def lost_lines(self):
        return [line for line in self.lines if line.lost]

    def reports(self):
        return [line.report() for line in self.lines]

    def dark_lines(self):
        return [line for line in self.lines if line.dark and not line.lost]

    def look_at_interfaces(self):
        """About once a second, from outside the output thread: a network interface that went away, or has another address, takes
        its line with it. The system alone may go on accepting packets that no cable carries."""
        for line in self.lines:
            if line.lost or not isinstance(line.writer,NetworkLine):
                continue
            why=line.writer.still_there()
            if why:
                line.failed(why)
                if self.independent:
                    line.lost=why
                else:
                    raise OSError(why)

    def bring_back(self,line,route=None):
        """Open a lost line again; OSError or ValueError when it is still away. It sends the home frame until released."""
        with self._line_lock:
            if self._stop.is_set() or not line.lost:
                return
            line.last={}                                        # what it sent before it went away is no longer on the stage
            self.timing.line_away(line.name)
            if route is None or "host" in route:                # a network line: a new socket, by the interface as it is now
                if line.writer is None:
                    line.writer=line.handle=NetworkLine(*line.away)
                else:
                    line.writer.open()
                line.returns+=1
                line.dark=True
                self._new_lane(line)
                line.lost=""
                return
            if line.handle is not None:
                old,line.handle=line.handle,None
                if old in self.ports:
                    self.ports.remove(old)
                try:
                    self._close_port(old)                       # its writer is not used while the line is lost
                except OSError:
                    if any(line in lane.lines and lane.given_up for lane in self.lanes):
                        raise
            if route is not None:
                writer,handle=USB_DRIVERS[route["protocol"]].open(route,line.universes[0])
                if self._stop.is_set():                         # output was switched off meanwhile
                    handle.close()
                    return
                self.ports.append(handle)
                line.writer,line.handle=writer,handle
                self.usb[line.universes[0]]=writer
            line.returns+=1
            line.dark=True                                      # before it counts as present: never lit by itself
            self._new_lane(line)
            line.lost=""

    def release_lines(self):
        """The operator's word: lines that came back follow the show again."""
        for line in self.lines:
            line.dark=False

    def close(self):
        try:
            super().close()
        finally:
            hanging = {id(line.handle) for lane in output_lanes.stop(self.lanes) for line in lane.lines}
            errors = []
            # An interface that hangs while it is opened again holds this lock. Output off does not wait for it: bring_back
            # looks at _stop after opening and closes what it opened.
            locked = self._line_lock.acquire(timeout=1)
            try:
                network = [line.handle for line in self.lines if isinstance(line.handle,NetworkLine)]
                for line in self.lines:
                    if line.handle in network and not line.lost and self._thread is not None and id(line.handle) not in hanging:
                        line.handle.finish()
                handles = self.ports + network
            finally:
                if locked:
                    self._line_lock.release()
            for handle in handles:
                try:
                    if id(handle) in hanging:
                        self._close_port(handle)
                    else:
                        handle.close()
                except OSError as exc:
                    errors.append(str(exc))
            if errors:
                raise OSError(" | ".join(errors))
