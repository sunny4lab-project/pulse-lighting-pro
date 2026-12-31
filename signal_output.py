"""What Pulse tells other programs and controllers (Phase 8D): MIDI out, MIDI clock and OSC to this computer. Nothing is sent until a person opens it.

Sent on a change, never asked for:
  cue started     program change = bank - 1 (when the bank is another one), then note 36 to 45 = place 1 to 10. The old note is let go. These are the
                  same messages Pulse understands, so a program can record them and play them back, and the keys of a controller can light up.
  own messages    for chosen cues any note, control or program change: start a song, a video, another desk.
  clock           24 ticks for each beat of the tempo Pulse uses, with start and stop. Tempo only: where a song is, Pulse does not know.
  timecode        MIDI timecode (MTC) while the timeline plays by its own clock: where it stands, four messages for each frame. A program that follows
                  timecode then plays along, also after a jump. Never while Pulse itself follows timecode.
  OSC             /pulse/state/cue (bank, place 1-10; 0 0: none), /pulse/state/blackout (0/1), /pulse/state/master (0-100), to 127.0.0.1 only.
The port is written to by a thread of its own: a stuck interface can delay neither the console nor DMX. What does not fit its queue is dropped and counted.
"""
import math
import queue
import socket
import struct
import threading
import time

NOTE = 36
ECHO = .25                       # seconds in which the same message coming back is an echo, not a person
KINDS = {"Note": "note_on", "Control": "control_change", "Program": "program_change"}
MOST = 200
CODES = {24: 0, 25: 1, 30: 3}    # frames a second: their number in MIDI timecode
JUMP = .04                       # seconds: the timeline stands elsewhere than the timecode that is being sent
DEFAULTS = {"port": "", "channel": 16, "cues": True, "clock": False, "code": False, "code_rate": 30, "osc": False, "osc_port": 9011, "messages": []}


def _whole(value, low, high):
    return type(value) is int and low <= value <= high


def clean_message(entry):
    """{"bank", "slot", "kind", "channel", "number", "value"} or ValueError."""
    if (not isinstance(entry, dict) or set(entry) != {"bank", "slot", "kind", "channel", "number", "value"} or entry["kind"] not in KINDS
            or not _whole(entry["bank"], 1, 9999) or not _whole(entry["slot"], 0, 9) or not _whole(entry["channel"], 1, 16)
            or not _whole(entry["number"], 0, 127) or not _whole(entry["value"], 0, 127)):
        raise ValueError("A message needs a cue, note, control or program 0-127, a value 0-127 and channel 1-16")
    return dict(entry)


def clean(values):
    """Settings as they may be kept; what makes no sense is left out."""
    values, result = values if isinstance(values, dict) else {}, {**DEFAULTS, "messages": []}
    if isinstance(values.get("port"), str) and len(values["port"]) <= 200 and values["port"].isprintable():
        result["port"] = values["port"]
    if _whole(values.get("channel"), 1, 16):
        result["channel"] = values["channel"]
    if _whole(values.get("osc_port"), 1024, 65535):
        result["osc_port"] = values["osc_port"]
    if values.get("code_rate") in CODES and type(values["code_rate"]) is int:
        result["code_rate"] = values["code_rate"]
    for name in ("cues", "clock", "code", "osc"):
        if type(values.get(name)) is bool:
            result[name] = values[name]
    for entry in values.get("messages", []) if isinstance(values.get("messages"), list) else []:
        try:
            result["messages"].append(clean_message(entry))
        except ValueError:
            pass
    del result["messages"][MOST:]
    return result


def osc(address, *numbers):
    def text(words):
        data = words.encode("ascii") + b"\0"
        return data + b"\0" * (-len(data) % 4)
    return text(address) + text("," + "i" * len(numbers)) + struct.pack(f">{len(numbers)}i", *numbers)


def timecode(seconds, rate):
    """(hours, minutes, seconds, frames); it starts again after 24 hours."""
    frames = int(seconds * rate + 1e-6) % (24 * 3600 * rate)
    whole, frames = divmod(frames, rate)
    return whole // 3600, whole // 60 % 60, whole % 60, frames


def quarter(piece, code, rate):
    """The value of one of the eight messages that together say one timecode."""
    hours, minutes, seconds, frames = code
    number = (frames, seconds, minutes, hours | CODES[rate] << 5)[piece // 2]
    return number >> 4 if piece % 2 else number & 15


class PortWatch:
    """Asks for the names of the MIDI ports now and then, beside the console: with some drivers the question takes long. ``names``: (inputs, outputs, when)."""
    EVERY = 2.0

    def __init__(self, backend, clock=time.monotonic):
        self.backend, self.clock, self.names, self.wanted = backend, clock, None, threading.Event()
        self.thread = None

    def want(self, on):
        if on and not self.wanted.is_set():
            self.names = None
            self.wanted.set()
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self.run, daemon=True, name="MIDI port names")
                self.thread.start()
        elif not on:
            self.wanted.clear()

    def look(self):
        backend = self.backend()
        self.names = tuple(backend.get_input_names()), tuple(backend.get_output_names()), self.clock()

    def run(self):
        while self.wanted.is_set():
            try:
                self.look()
            except Exception:                     # a driver that cannot answer says nothing about the ports
                pass
            time.sleep(self.EVERY)


class MidiSender:
    """An open port and the thread that writes to it."""
    def __init__(self, backend, name, clock=time.monotonic):
        self.backend, self.name, self.clock = backend, name, clock
        self.port = backend.open_output(name)     # here, so that a wrong name is told to the person at once
        self.waiting, self.sent, self.dropped, self.problem = queue.Queue(maxsize=256), 0, 0, ""
        self.code, self.code_late, self.codes = None, 0.0, 0         # code: (seconds of the timeline, at which time, frames a second), or None
        self.bpm, self.ticking, self.ticks, self.closing, self.late = None, False, 0, False, 0.0
        self.thread = threading.Thread(target=self.run, daemon=True, name="MIDI out")
        self.thread.start()

    def send(self, *messages):
        for message in messages:
            try:
                self.waiting.put_nowait(message)
            except queue.Full:
                self.dropped += 1

    def code_at(self, now):
        """The seconds that the timecode being sent says now."""
        code = self.code
        return None if code is None else code[0] + now - code[1]

    def _code(self, now, running):
        """MIDI timecode that is due. ``running``: (what is sent, number of the next quarter frame). Returns the same, and when to come back."""
        code = None if self.closing else self.code
        if code is None:
            return None, None
        start, at, rate = code
        if running is None or running[0] is not code:
            # A new place: the whole code at once, then quarter frames from the next pair of frames on.
            hours, minutes, seconds, frames = timecode(max(0.0, start + now - at), rate)
            self._write(self.backend.Message("sysex", data=(0x7F, 0x7F, 1, 1, hours | CODES[rate] << 5, minutes, seconds, frames)))
            running = code, (int(max(0.0, start + now - at) * rate / 2) + 1) * 8
        due = lambda number: at - start + number / (4 * rate)
        number = running[1]
        if now >= due(number):
            self.code_late = max(self.code_late * .99, now - due(number))
            if now - due(number) > .1:                    # held up: say anew where it stands, never a burst of old ones
                return None, now
            piece, pair = number % 8, number // 8
            self._write(self.backend.Message("quarter_frame", frame_type=piece, frame_value=quarter(piece, timecode(pair * 2 / rate, rate), rate)))
            number, self.codes = number + 1, self.codes + 1
        return (code, number), due(number)

    def _write(self, message):
        self.port.send(message)
        self.sent += 1

    def run(self):
        make, due, coding = self.backend.Message, 0.0, None
        try:
            while True:
                now = self.clock()
                bpm = None if self.closing else self.bpm
                if bpm and not self.ticking:
                    self._write(make("start"))
                    self.ticking, due = True, now
                elif not bpm and self.ticking:
                    self._write(make("stop"))
                    self.ticking = False
                if self.ticking and now >= due:
                    self._write(make("clock"))
                    self.ticks, self.late = self.ticks + 1, max(self.late * .99, now - due)
                    due += 60 / (24 * bpm)
                    if due < now:                 # held up: go on from now, never catch up with a burst
                        due = now + 60 / (24 * bpm)
                coding, next_code = self._code(self.clock(), coding)
                wait = min(due if self.ticking else math.inf, next_code if next_code is not None else math.inf) - self.clock()
                try:
                    message = self.waiting.get(timeout=max(0, min(wait, .05)))
                except queue.Empty:
                    if self.closing and not self.ticking:      # "stop" is told before the port closes
                        break
                    continue
                self._write(message)
        except Exception as exc:                  # the interface is gone, or its driver failed
            self.problem = str(exc) or type(exc).__name__
        finally:
            try:
                self.port.close()
            except Exception:
                pass

    def close(self, wait=1.0):
        self.closing = True
        self.thread.join(wait)                    # an interface that hangs is left to its own thread

    @property
    def alive(self):
        return self.thread.is_alive() and not self.closing


class SignalOutput:
    """Compares the console with what was last told. ``tick`` is called from the console's own clock."""
    def __init__(self, app, backend=None, clock=time.monotonic):
        self.app, self._module, self.clock = app, backend, clock
        self.settings, self.sender, self.wanted, self.words = clean({}), None, False, "Closed"
        self.socket, self.told, self.heard, self.spoken = None, {}, {}, 0.0

    def backend(self):
        if self._module is None:
            import midi_system
            self._module = midi_system.SYSTEM
        return self._module

    def change(self, **more):
        self.settings = clean({**self.settings, **more})
        self.told.clear()

    def devices(self):
        return list(self.backend().get_output_names())

    # ----- the port -----
    def open(self):
        """Raises what the driver says when the port cannot be opened."""
        self.close()
        if not self.settings["port"]:
            raise ValueError("Choose a MIDI output first")
        try:
            self.sender = MidiSender(self.backend(), self.settings["port"], self.clock)
        except ImportError:
            raise ValueError("This copy of Pulse has no MIDI part") from None
        self.wanted, self.words = True, "Open"
        self.told.clear()

    def close(self):
        sender, self.sender, self.wanted, self.words = self.sender, None, False, "Closed"
        if sender is not None:
            self._let_go(sender)
            sender.close()

    def watch(self, outputs):
        """``outputs``: the ports there are now. One that was pulled out is opened again when it is back, and told how things stand."""
        if not self.wanted:
            return
        there = self.settings["port"] in outputs
        if self.sender is not None and (not there or not self.sender.alive):
            sender, self.sender = self.sender, None
            sender.close(0)
            self.words = f"Lost: {sender.problem or 'the port is gone'}. Waiting for it"
        elif self.sender is None and there:
            try:
                self.open()
                self.words = "Open again"
            except Exception as exc:
                self.wanted, self.words = True, f"Waiting: {exc}"

    # ----- what is said -----
    def _let_go(self, sender):
        note = self.told.pop("note", None)
        if note is not None:
            sender.send(self.backend().Message("note_off", channel=note[0], note=note[1]))

    def _midi(self, kind, channel, number, value):
        name = {"note_on": ("note", "velocity"), "control_change": ("control", "value"), "program_change": ("program", None)}[kind]
        message = self.backend().Message(kind, channel=channel - 1, **{name[0]: number}, **({name[1]: value} if name[1] else {}))
        self.heard[kind, channel - 1, number] = self.clock()
        self.sender.send(message)

    def echo(self, message):
        """Asked by midi_input: does this come back from what was just sent?"""
        number = {"note_on": "note", "control_change": "control", "program_change": "program"}.get(message.type)
        if number is None or not self.heard:
            return False
        now = self.clock()
        self.heard = {key: at for key, at in self.heard.items() if now - at <= ECHO}
        return (message.type, message.channel, getattr(message, number)) in self.heard

    def cue(self, key, own=True):
        settings, sender = self.settings, self.sender
        self._let_go(sender)
        if key is None:
            return
        bank, slot = key
        if settings["cues"]:
            if bank <= 128 and self.told.get("bank") != bank:
                self._midi("program_change", settings["channel"], bank - 1, None)
                self.told["bank"] = bank
            self._midi("note_on", settings["channel"], NOTE + slot, 100)
            self.told["note"] = settings["channel"] - 1, NOTE + slot
        for entry in settings["messages"] if own else ():
            if (entry["bank"], entry["slot"]) == (bank, slot):
                self._midi(KINDS[entry["kind"]], entry["channel"], entry["number"], entry["value"])

    def tick(self, tempo=None):
        """``tempo``: beats a minute that the console uses now, or None."""
        app = self.app
        active = app.active_cue if isinstance(app.active_cue, tuple) and len(app.active_cue) == 2 and all(type(v) is int for v in app.active_cue) else None
        if self.sender is not None:
            count = getattr(app, "cues_started", 0)
            if self.told.get("cue") != (active, count):
                first = "cue" not in self.told
                self.told["cue"] = active, count
                self.cue(active, own=not first)   # just opened: show which cue is on, but start nobody's song with it
            own = app.sync.source == "MIDI Clock"
            # Without a beat for a while the last tempo goes on: stop and start again would throw the other program back to the beginning.
            self.sender.bpm = (tempo or self.sender.bpm) if self.settings["clock"] and not own else None
            self.sender.code = self._timeline(self.sender)
            if self.sender.alive and not self.words.startswith("Open again"):
                self.words = "Open. No clock is sent, because Pulse itself follows one" if self.settings["clock"] and own else "Open"
        if self.settings["osc"]:
            self.osc(active)
        elif self.socket is not None:
            self.socket.close()
            self.socket = None

    def _timeline(self, sender):
        """Where the timeline stands, for the timecode; the same object as before for as long as it runs on without a jump."""
        status = getattr(self.app, "timeline_status", None)
        if not self.settings["code"] or status is None:
            return None
        found, now = status(), self.clock()
        if not found["running"] or found["paused"] or found["clock"] != "Internal":
            return None                           # other programs that follow timecode stop when no more comes
        before = sender.code
        if before is not None and before[2] == self.settings["code_rate"] and abs(sender.code_at(now) - found["position"]) < JUMP:
            return before
        return found["position"], now, self.settings["code_rate"]

    def osc(self, active):
        now, port = self.clock(), self.settings["osc_port"]
        listener = getattr(getattr(self.app, "osc_input", None), "socket", None)
        if listener is not None and listener.getsockname()[1] == port:
            return                                # never to itself
        try:
            master = max(0, min(100, round(float(self.app.master.get()))))
        except (ValueError, TypeError, ArithmeticError):
            master = 100
        except Exception:                         # an empty field while somebody types in it
            return
        state = {"cue": (active[0], active[1] + 1) if active else (0, 0), "blackout": (int(bool(self.app.patch.blackout)),), "master": (master,)}
        every = now - self.spoken >= 2.0          # again and again, for a program that is started later
        if every:
            self.spoken = now
        if self.socket is None:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.setblocking(False)
        for name, numbers in state.items():
            if every or self.told.get(f"osc {name}") != numbers:
                self.told[f"osc {name}"] = numbers
                try:
                    self.socket.sendto(osc(f"/pulse/state/{name}", *numbers), ("127.0.0.1", port))
                except OSError:                   # nobody listens there yet
                    pass

    def stop(self):
        self.close()
        if self.socket is not None:
            self.socket.close()
            self.socket = None
