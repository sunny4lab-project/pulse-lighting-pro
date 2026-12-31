"""Everything about working with other programs that is not a protocol of its own (Phase 8D): linked keys, signals out, ports that come back, profiles.

A profile is a name for one way of working: the control mappings, which MIDI input, output and OSC port, where the tempo comes from, what is
sent. Taking one opens nothing; "Connect" opens what it names. It never holds a permission: neither the mapped blackout nor "outside control while
Output is on". The mappings in use are kept on this computer by themselves and are there again after a restart.
"""
import json
import os
import re
import tempfile
from pathlib import Path

from integration_profiles import IntegrationProfiles
from key_triggers import KeyTriggers
from signal_output import PortWatch, SignalOutput, clean

MOST, LARGEST = 64, 4 * 1024 * 1024
FILE = "sync-profiles.json"
# Beginnings, not promises: they set the tempo source and what is sent, and hold no mappings. None was tried with the real program yet (docs/phase8).
STARTERS = {
    "Any music program (MIDI clock to Pulse)": {"tempo": ["MIDI Clock", 120.0, 0.0]},
    "Pulse gives the tempo (MIDI clock out)": {"tempo": ["Internal", 120.0, 0.0], "out": {"clock": True, "cues": False}},
    "MIDI controller with lights in its keys": {"out": {"cues": True}},
    "Companion or Stream Deck (OSC)": {"osc_port": 9010, "out": {"osc": True, "cues": False}},
    "Pulse Studio (MIDI clock and OSC)": {"tempo": ["MIDI Clock", 120.0, 0.0], "osc_port": 9010, "out": {"osc": True, "cues": True}},
}


def name_of(text):
    text = " ".join(str(text).split())
    if not 1 <= len(text) <= 60 or not text.isprintable():
        raise ValueError("A profile needs a name of 1 to 60 letters")
    return text


def checked(profile, queue=None):
    """A profile as it may be used. ValueError when it is none; a bad part is never passed over in silence."""
    from sync_clock import SyncClock
    if not isinstance(profile, dict) or profile.get("pulse_sync_profile") != 1:
        raise ValueError("This is not a synchronization profile of Pulse")
    result = {"pulse_sync_profile": 1}
    if "mappings" in profile:
        trial = IntegrationProfiles(queue)
        trial.take(profile["mappings"])
        result["mappings"] = trial.payload()
    if "tempo" in profile:
        source, bpm, offset = profile["tempo"] if isinstance(profile["tempo"], (list, tuple)) and len(profile["tempo"]) == 3 else (None, None, None)
        if type(bpm) not in (int, float) or type(offset) not in (int, float):
            raise ValueError("The tempo of this profile makes no sense")
        SyncClock().configure(source, bpm, offset)
        result["tempo"] = [source, float(bpm), float(offset)]
    port, channel = profile.get("midi_in", ""), profile.get("midi_channel", 0)
    if not isinstance(port, str) or len(port) > 200 or not (port == "" or port.isprintable()) or type(channel) is not int or not 0 <= channel <= 16:
        raise ValueError("The MIDI input of this profile makes no sense")
    result.update(midi_in=port, midi_channel=channel)
    osc = profile.get("osc_port", 0)
    if type(osc) is not int or not (osc == 0 or 1024 <= osc <= 65535):
        raise ValueError("The OSC port of this profile makes no sense")
    result["osc_port"] = osc
    result["out"] = clean(profile.get("out"))
    result["keys"] = profile.get("keys") is True
    return result


def path():
    from operator_preferences import preferences_path
    return preferences_path().with_name(FILE)


def write(target, data):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=target.parent, prefix=".pulse-sync-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=1)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, target)
    finally:
        Path(temp).unlink(missing_ok=True)


def read(source):
    with Path(source).open("rb") as file:
        data = file.read(LARGEST + 1)
    if len(data) > LARGEST:
        raise ValueError("This file is too large for a synchronization profile")
    return json.loads(data)


class SyncDesk:
    def __init__(self, app, backend=None):
        self.app, self.out, self.keys = app, SignalOutput(app, backend), KeyTriggers(app)
        self.watch = PortWatch(self.out.backend)
        self.outside_live, self.blocked, self.midi_in, self.midi_lost, self.seen = False, 0, None, False, None
        self.profiles, self.name, self.problem = {}, "", ""
        self.load()
        app.r.bind("<Destroy>", lambda e: self.stop() if e.widget is app.r else None, add="+")

    # ----- what commands ask for -----
    def transport(self, name):
        app, deck = self.app, getattr(self.app, "performance_deck", None)
        {"GO": app.go_next_cue, "Previous": app.go_previous_cue, "Hold": app.hold_cue, "Stop": app.stop_playback, "Release": app.release_overrides,
         "Tap tempo": deck.tap if deck is not None else app.sync.tap}[name]()

    def look(self, name):
        deck = getattr(self.app, "performance_deck", None)
        if deck is not None and any(entry["name"] == name for entry in deck.looks):
            deck.quick_look(name)

    def allow_live(self, on):
        """A person who may switch the output on may also let other programs play while it is. Only until Pulse is closed."""
        if on and not self.app.command_allowed("hardware", notify=False):
            return False
        self.outside_live, self.blocked = bool(on), 0
        return True

    # ----- ports that come and go -----
    def midi_opened(self, name):
        """The person opened (or closed: None) the MIDI input."""
        self.midi_in, self.midi_lost = name, False

    def tick(self):
        app, out = self.app, self.out
        self.watch.want(bool(self.midi_in or out.wanted))
        names = self.watch.names
        if names is not None and names is not self.seen:
            self.seen = names
            self._input(names[0])
            out.watch(names[1])
        out.tick(app.sync.tempo(getattr(app, "detected_bpm", None)))

    def _input(self, there):
        midi, page = self.app.midi_input, getattr(self.app, "sync_page", {})
        say = page.get("midi_words", lambda _w: None)
        if self.midi_in is None:
            return
        if self.midi_in not in there:
            if not self.midi_lost:
                midi.stop()                       # its clock stops by itself: Pulse goes on with its own tempo
                self.midi_lost = True
                say(f"{self.midi_in} is gone. Pulse opens it again when it is back")
        elif self.midi_lost:
            try:
                midi.start(self.midi_in)
                self.midi_lost = False
                say(f"{self.midi_in} is back")
            except Exception as exc:              # still busy: the next look tries again
                say(f"{self.midi_in}: {exc}")

    # ----- profiles -----
    def now(self):
        app = self.app
        profile = {"pulse_sync_profile": 1, "mappings": app.control_profiles.payload(), "out": self.out.settings, "keys": self.keys.on,
                   "tempo": [app.sync.source, app.sync.internal, app.sync.offset]}
        values = app.sync_page["values"]() if hasattr(app, "sync_page") else ("", "Omni", 0)
        profile.update(midi_in=self.midi_in or values[0], midi_channel=0 if values[1] == "Omni" else int(values[1]),
                       osc_port=values[2] if type(values[2]) is int and 1024 <= values[2] <= 65535 else 0)
        return checked(profile, app.commands)

    def load(self):
        """At the start of Pulse. Mappings and settings come back; no port is opened."""
        try:
            data = read(path())
            if not isinstance(data, dict):
                raise ValueError("it is not a list of profiles")
            entries = data["profiles"] if isinstance(data, dict) and isinstance(data.get("profiles"), dict) else {}
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:
            self.problem = f"The kept profiles could not be read: {exc}"
            return
        for name, entry in list(entries.items())[:MOST]:
            try:
                self.profiles[name_of(name)] = checked(entry, self.app.commands)
            except (ValueError, TypeError, KeyError):
                self.problem = f"The profile {str(name)[:60]} is damaged and was left out"
        try:
            if data.get("last") is not None:
                last = checked(data["last"], self.app.commands)
                self.app.control_profiles.take(last["mappings"])
                self.out.settings, self.keys.on = last["out"], last["keys"]
                self.last = last
        except (ValueError, TypeError, KeyError):
            self.problem = "The mappings used last could not be read"

    last = None

    def keep(self):
        """After every change. A disk that refuses is told, and nothing else happens."""
        try:
            self.last = self.now()
            write(path(), {"version": 1, "last": self.last, "profiles": self.profiles})
            self.problem = ""
        except (OSError, ValueError) as exc:
            self.problem = f"Not kept: {exc}"
        return not self.problem

    def save_as(self, name):
        name = name_of(name)
        if name not in self.profiles and len(self.profiles) >= MOST:
            raise ValueError(f"Pulse keeps at most {MOST} profiles. Delete one first")
        self.profiles[name], self.name = self.now(), name
        return self.keep()

    def delete(self, name):
        self.profiles.pop(name, None)
        self.name = "" if self.name == name else self.name
        return self.keep()

    def close_ports(self):
        self.out.close()
        page = getattr(self.app, "sync_page", None)
        if page is not None and (self.app.midi_input.port is not None or self.midi_in):
            page["close_midi"]()

    def take(self, name):
        """Use a kept profile or a beginning. Open ports are closed first: they belong to the way of working before."""
        starter = name not in self.profiles
        profile = checked({"pulse_sync_profile": 1, **STARTERS[name]} if starter else self.profiles[name], self.app.commands)
        if starter:                               # a beginning changes only what it names
            before = self.now()
            profile = {**before, **{k: profile[k] for k in STARTERS[name] if k != "out"}, "out": clean({**before["out"], **STARTERS[name].get("out", {})})}
        self.close_ports()
        app = self.app
        app.control_profiles.take(profile["mappings"])
        if "tempo" in profile:
            app.sync.configure(*profile["tempo"])
        self.out.change(**profile["out"])
        self.keys.on, self.name = profile["keys"], "" if starter else name
        if hasattr(app, "sync_page"):
            app.sync_page["fields"](profile["midi_in"], profile["midi_channel"], profile["osc_port"])
        self.keep()
        if hasattr(app, "mapping_refresh"):
            app.mapping_refresh()
        return profile

    def connect(self):
        """Open what is chosen now. [(what, "" or why not)]"""
        app, told, chosen = self.app, [], self.now()
        if app.bench_connected or app.armed:
            return [("", "Disconnect the USB bench first")]
        if chosen["midi_in"] and app.midi_input.port is None:
            app.sync_page["fields"](chosen["midi_in"], chosen["midi_channel"], chosen["osc_port"])
            app.sync_page["open_midi"]()
            told.append((f"MIDI in, {chosen['midi_in']}", "" if app.midi_input.port is not None else "not there or in use"))
        if chosen["out"]["port"] and self.out.sender is None:
            try:
                self.out.open()
                told.append((f"MIDI out, {chosen['out']['port']}", ""))
            except Exception as exc:
                told.append((f"MIDI out, {chosen['out']['port']}", str(exc) or "not there"))
        return told

    def export(self, name, target):
        write(target, {**self.profiles[name], "name": name})

    def bring(self, source):
        """A profile from a file, or the plain mapping file of an older Pulse. It is kept under its name and not used yet."""
        data = read(source)
        if isinstance(data, dict) and "pulse_sync_profile" not in data and "mappings" in data:
            data = {"pulse_sync_profile": 1, "mappings": data}
        profile = checked(data, self.app.commands)
        profile.setdefault("mappings", IntegrationProfiles(self.app.commands).payload())
        try:
            name = name_of(data.get("name") or Path(source).stem)
        except ValueError:
            name = "Profile from a file"
        wanted, count = re.sub(r" \(\d+\)$", "", name)[:54], 2
        while name in self.profiles:
            name, count = f"{wanted} ({count})", count + 1
        if len(self.profiles) >= MOST:
            raise ValueError(f"Pulse keeps at most {MOST} profiles. Delete one first")
        self.profiles[name] = profile
        self.keep()
        return name

    def stop(self):
        self.watch.want(False)
        self.out.stop()
