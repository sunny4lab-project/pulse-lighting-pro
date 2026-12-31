"""Optional MIDI surface input and MIDI Time Code monitoring."""
from dataclasses import dataclass
from queue import Queue, Empty, Full
import time


STALE = 1.0                       # seconds after which a pressed key of a controller is no longer meant for now


@dataclass(frozen=True)
class Timecode:
    hour: int
    minute: int
    second: int
    frame: int
    rate: str

    def __str__(self):
        return f"{self.hour:02}:{self.minute:02}:{self.second:02}:{self.frame:02} · {self.rate} fps"

    def seconds(self):
        minutes = self.hour * 60 + self.minute
        whole = minutes * 60 + self.second
        if self.rate == "29.97 drop":
            frames = whole * 30 + self.frame - 2 * (minutes - minutes // 10)
            return frames * 1001 / 30000
        return whole + self.frame / int(self.rate)


class MidiInput:
    def __init__(self, queue, backend=None):
        self.queue = queue
        self.backend = backend
        self.port = None
        self.messages = 0
        self.timecode = None
        self.timecode_updated = None
        self._quarter = []
        self._quarter_stamp = None
        self.channel = None
        self.clock_receiver = None
        self.event_receiver = None
        self.transport_receiver = None
        self.stick_receiver = None                           # joystick.Joystick.midi: the messages of a stick go nowhere else
        self._incoming = None
        self.echo = None                                     # signal_output: is this what Pulse itself has just sent?
        self.late_allowed = lambda trigger: False            # what counts however late it comes: a linked blackout
        self.echoes = self.late = 0

    def _backend(self):
        if self.backend is None:
            import midi_system
            self.backend = midi_system.SYSTEM
        return self.backend

    def devices(self):
        return self._backend().get_input_names()

    def start(self, name):
        if self.port is not None:
            raise RuntimeError("Disconnect MIDI before choosing another port")
        if self.clock_receiver is None:
            self.port = self._backend().open_input(name)
        else:
            incoming = Queue(maxsize=256)
            def receive(message):
                try:
                    incoming.put_nowait((message,time.monotonic()))
                except Full:
                    pass
            self.port = self._backend().open_input(name,callback=receive)
            self._incoming = incoming
        self.messages = 0
        self.timecode = None
        self.timecode_updated = None
        self._quarter.clear()

    def stop(self):
        port, self.port = self.port, None
        self._incoming = None
        self.timecode = self.timecode_updated = None
        self._quarter.clear()
        if port is not None:
            port.close()

    def _decode_time(self, hours, minutes, seconds, frames, stamp=None):
        rate, hours = hours >> 5, hours & 31
        if rate == 2 and minutes % 10 and seconds == 0 and frames < 2:
            return
        if (rate < 4 and hours < 24 and minutes < 60 and seconds < 60
                and frames < (24, 25, 30, 30)[rate]):
            self.timecode = Timecode(hours, minutes, seconds, frames, ("24", "25", "29.97 drop", "30")[rate])
            self.timecode_updated=time.monotonic() if stamp is None else stamp

    def fresh_timecode(self):
        if (self.port is not None and not getattr(self.port, "closed", False)
                and self.timecode_updated is not None
                and 0 <= time.monotonic()-self.timecode_updated <= .75):
            return self.timecode
        return None

    def accept(self, message, bank, stamp=None):
        self.messages += 1
        channel=getattr(message,"channel",None)
        if channel is not None and self.channel is not None and channel!=self.channel:
            return
        if self.stick_receiver is not None and channel is not None and self.stick_receiver(message):
            return
        if self.echo is not None and self.echo(message):
            self.echoes += 1                                 # sent back by the other program: acting on it would go round for ever
            return
        if (stamp is not None and message.type in ("note_on", "program_change") and time.monotonic() - stamp > STALE
                and not self.late_allowed(f"note:{channel+1}:{message.note}" if message.type == "note_on" else f"pc:{channel+1}:{message.program}")):
            self.late += 1                                   # Pulse was busy: a GO of long ago must not change the stage now
            return
        if self.event_receiver is not None and channel is not None:
            if message.type == "note_on" and message.velocity:
                if self.event_receiver("MIDI",f"note:{channel+1}:{message.note}", (message.velocity,)):
                    return
            elif message.type == "control_change":
                if self.event_receiver("MIDI",f"cc:{channel+1}:{message.control}", (message.value,)):
                    return
            elif message.type == "program_change":
                if self.event_receiver("MIDI",f"pc:{channel+1}:{message.program}", ()):
                    return
        if message.type=="clock" and self.clock_receiver is not None:
            self.clock_receiver(stamp)
        elif message.type in ("start","stop","continue","songpos"):
            if self.transport_receiver is not None:
                self.transport_receiver(message.type,getattr(message,"pos",0))
        elif message.type == "note_on" and message.velocity and 36 <= message.note <= 45:
            self.queue.submit("cue", bank=bank, slot=message.note - 36)
        elif message.type == "control_change" and message.control == 7:
            self.queue.submit("master", value=round(message.value * 100 / 127))
        elif message.type=="control_change" and 20<=message.control<=29:
            self.queue.submit("fader",bank=bank,slot=message.control-20,value=round(message.value*100/127))
        elif message.type=="program_change":
            new_bank=message.program+1
            return new_bank if self.queue.submit("bank",value=new_bank) else None
        elif message.type == "quarter_frame":
            stamp = time.monotonic() if stamp is None else stamp
            part = message.frame_type
            if self._quarter:
                first = self._quarter[0][0]
                expected = len(self._quarter) if first == 0 else 7-len(self._quarter)
                if part != expected or not 0 <= stamp-self._quarter_stamp <= .1:
                    self._quarter.clear()
            if not self._quarter and part not in (0, 7):
                return
            self._quarter.append((part, message.frame_value))
            self._quarter_stamp = stamp
            if len(self._quarter) == 8:
                ordered = [value for _, value in sorted(self._quarter)]
                combined = [ordered[index] | (ordered[index + 1] << 4) for index in range(0, 8, 2)]
                self._decode_time(*reversed(combined),stamp=stamp)
                self._quarter.clear()
        elif message.type == "sysex":
            self._quarter.clear()
            data = tuple(message.data)
            if len(data) == 8 and data[0] == 0x7f and data[2:4] == (1, 1):
                self._decode_time(*data[4:],stamp=stamp)

    def poll(self, bank):
        if self.port is None:
            return
        for _ in range(32):
            if self._incoming is None:
                message,stamp = self.port.poll(),None
            else:
                try:
                    message,stamp = self._incoming.get_nowait()
                except Empty:
                    return
            if message is None:
                return
            bank=self.accept(message,bank,stamp) or bank
