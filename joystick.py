"""Aiming with a joystick: push, and the chosen lights glide that way; let go, and they stay where they are.

A stick says how fast, not where to. So it does not matter that it springs back to the middle, one push moves many lights each from its own
place, and slow movements are fine ones: 65,536 steps instead of the 128 of a MIDI message.

The rules:
  * only lights a person has chosen. Without a choice it does nothing, although a slider would then mean every light;
  * off until it is switched on, and it changes only pan and tilt, and zoom where a person taught it that: no cue, no dimmer,
    no blackout, no output;
  * the permission to play, the movement limits of the show, and one step to undo for each push, as for every other hand on the lights;
  * it stands still when the stick is gone, when the console is locked, and when a MIDI stick has said nothing for SILENT seconds (its last
    word may have been lost on the way);
  * a USB joystick is known by its name: another one in its place does nothing until it was taught, because its axes may mean other things."""
import re
import time

STEP_MS = 40
DEAD = .12                                                  # so much around the middle is no push: sticks never rest exactly
SPEEDS = {"Slow": 24.0, "Normal": 12.0, "Fast": 6.0}        # seconds for the whole range of a head at a full push
FINE = .25                                                  # with the left shoulder key of a game controller
PAUSE = .5                                                  # a push ends when the stick was in the middle for so long
SILENT = 10.0
MOST = 256                                                  # lights moved at once
WAYS = ("right", "left", "up", "down")
ZOOM = ("wider", "narrower")                                # a twist or a knob that springs back, when a person has taught it
TRIGGER = re.compile(r"(?:usb:[a-z0-9]{1,8}|pitch:(?:[1-9]|1[0-6])|cc:(?:[1-9]|1[0-6]):(?:\d|[1-9]\d|1[01]\d|12[0-7]))\Z")


def clean(data):
    """The settings as they may be kept. What is not understood is left out."""
    data = data if isinstance(data, dict) else {}

    def ways(kind):
        found, kept = data.get(kind) if isinstance(data.get(kind), dict) else {}, {}
        for way in (*WAYS, *ZOOM):
            entry = found.get(way)
            if (isinstance(entry, (list, tuple)) and len(entry) == 3 and isinstance(entry[0], str) and TRIGGER.match(entry[0])
                    and entry[0].startswith("usb:") == (kind == "usb")
                    and all(type(v) in (int, float) and 0 <= v <= 1 for v in entry[1:]) and abs(entry[1] - entry[2]) >= .2):
                kept[way] = [entry[0], float(entry[1]), float(entry[2])]
        return kept
    name = data.get("usb_name")
    return {"pad": data.get("pad") is True, "midi_on": data.get("midi_on") is True, "midi": ways("midi"),
            "usb_on": data.get("usb_on") is True, "usb": ways("usb"), "usb_name": name[:120] if isinstance(name, str) and name.isprintable() else "",
            "speed": data.get("speed") if data.get("speed") in SPEEDS else "Normal",
            "turn_pan": data.get("turn_pan") is True, "turn_tilt": data.get("turn_tilt") is True}


def bend(value):
    """The push without the dead middle, gentle at first: half a push is a quarter of the speed."""
    size = abs(value)
    if size <= DEAD:
        return 0.0
    size = min(1.0, (size - DEAD) / (1 - DEAD))
    return size * size * (1 if value > 0 else -1)


class Learner:
    """Hears a stick that is pushed one way and let go: which message or axis it was, where it rests and where it ends."""

    def __init__(self, way, clock=time.monotonic, kind="midi"):
        self.way, self.clock, self.heard, self.last, self.kind, self.rest = way, clock, {}, None, kind, {}

    def look(self, axes):
        """A USB stick is looked at, it does not speak: what it says first is where it rests."""
        for axis, value in axes.items():
            trigger = f"usb:{axis}"
            before = self.heard.get(trigger, [self.rest.setdefault(trigger, value)])[-1]
            if abs(value - before) >= .02:                   # less is the tremble of its sensor
                self.hear(trigger, value)

    def hear(self, trigger, value):
        self.heard.setdefault(trigger, []).append(value)
        del self.heard[trigger][:-400]
        self.last = self.clock()

    def found(self):
        """[trigger, rest, full] once the stick was quiet for a moment, else None."""
        if self.last is None or self.clock() - self.last < .5:
            return None
        best = None
        for trigger, values in self.heard.items():
            rest = values[-1]
            if trigger in self.rest and abs(rest - self.rest[trigger]) > .15:
                continue                                     # a throttle or a dial that stays where it is left: it would move the lights for ever
            full = max(values, key=lambda v: abs(v - rest))
            if len(values) > 3 and full == values[0]:
                continue                                     # the same, for MIDI: it went one way and never came back
            if abs(full - rest) >= .3 and (best is None or abs(full - rest) > abs(best[2] - best[1])):
                best = [trigger, rest, full]
        if best is None:
            self.heard, self.last = {}, None                 # a touch, no push: go on listening
        return best


class Joystick:
    def __init__(self, app, pad=None, clock=time.monotonic, usb=None):
        from gamepad import Gamepad
        from usb_joystick import UsbStick
        self.app, self.clock = app, clock
        self.settings = clean(getattr(app, "operator_preferences", {}).get("joystick"))
        self.pad = pad if pad is not None else Gamepad()
        self.usb = usb if usb is not None else UsbStick()
        self.values, self.heard_at, self.learner = {}, None, None       # of the MIDI messages in use
        self.push = None                                     # the push that is going on
        self.words, self.stick, self.last = "", (0.0, 0.0), None
        self.refused = False

    # ----- settings -----
    def change(self, **more):
        self.settings = clean({**self.settings, **more})
        self.app.operator_preferences["joystick"] = self.settings
        self.values, self.heard_at = {}, None
        if not self.settings["usb_on"] and self.learner is None:
            self.usb.close()

    @property
    def on(self):
        return self.settings["pad"] or self.settings["midi_on"] or self.settings["usb_on"]

    @property
    def wants_midi(self):
        """MIDI is asked more often while a stick may speak there."""
        return self.learner is not None and self.learner.kind == "midi" or self.settings["midi_on"] and bool(self.settings["midi"])

    # ----- MIDI in -----
    def midi(self, message):
        """Every MIDI message comes here first. True: it belonged to the stick, and nobody else should act on it."""
        if message.type == "pitchwheel":
            trigger, value = f"pitch:{message.channel + 1}", (message.pitch + 8192) / 16383
        elif message.type == "control_change":
            trigger, value = f"cc:{message.channel + 1}:{message.control}", message.value / 127
        else:
            return False
        value = max(0.0, min(1.0, value))
        if self.learner is not None and self.learner.kind == "midi":
            self.learner.hear(trigger, value)
            return True
        if not self.settings["midi_on"] or not any(entry[0] == trigger for entry in self.settings["midi"].values()):
            return False
        self.values[trigger], self.heard_at = value, self.clock()
        return True

    def learn(self, way, kind="midi"):
        self.learner = Learner(way, self.clock, kind) if way in (*WAYS, *ZOOM) else None

    def learned(self):
        """Asked by the window some times a second: the way that was just learned, or None."""
        if self.learner is not None and self.learner.kind == "usb":
            self.learner.look(self.usb.read() or {})
        entry = self.learner.found() if self.learner is not None else None
        if entry is None:
            return None
        (way, kind), self.learner = (self.learner.way, self.learner.kind), None
        known = self.settings[kind]
        if kind == "usb" and self.usb.name != self.settings["usb_name"]:
            known = {}                                       # another joystick: nothing of the old one holds
        self.change(**{kind: {**known, way: entry}}, **({"usb_name": self.usb.name} if kind == "usb" else {}))
        return way

    def from_midi(self):
        if not self.settings["midi_on"] or not self.settings["midi"]:
            return None
        port = getattr(getattr(self.app, "midi_input", None), "port", None)
        if port is None or getattr(port, "closed", False):
            self.values, self.heard_at = {}, None
            return None
        if self.heard_at is not None and self.clock() - self.heard_at > SILENT:
            self.values = {}
        return self.pushed("midi", self.values)

    def pushed(self, kind, values):
        """(right, up, fine, wider) from the values of a stick that was taught."""
        def share(way):
            entry = self.settings[kind].get(way)
            if entry is None or entry[0] not in values:
                return 0.0
            trigger, rest, full = entry
            return max(0.0, min(1.0, (values[trigger] - rest) / (full - rest)))
        return share("right") - share("left"), share("up") - share("down"), False, share("wider") - share("narrower")

    def from_usb(self):
        if not self.settings["usb_on"] or self.learner is not None and self.learner.kind == "usb":
            return None
        axes = self.usb.read()
        if axes is None or not self.settings["usb"] or self.usb.name != self.settings["usb_name"]:
            return None
        return self.pushed("usb", {f"usb:{axis}": value for axis, value in axes.items()})

    # ----- moving -----
    def read(self):
        """(right, up, fine, wider) of the stick that is pushed furthest."""
        pad = self.pad.read() if self.settings["pad"] else None
        found = [v for v in ((*pad, 0.0) if pad is not None else None, self.from_midi(), self.from_usb()) if v is not None]
        return max(found, key=lambda v: abs(v[0]) + abs(v[1]) + abs(v[3])) if found else None

    def missing(self):
        """Why no stick can be read."""
        s = self.settings
        if s["usb_on"] and self.usb.name:
            return "This joystick has to be taught first" if self.usb.name != s["usb_name"] or not s["usb"] else "No joystick found"
        return "No joystick heard yet" if s["midi_on"] and not s["pad"] and not s["usb_on"] else "No joystick found"

    def tick(self):
        """Every STEP_MS. Returns True while a light moves."""
        now = self.clock()
        passed = min(.1, now - self.last) if self.last is not None else 0.0
        self.last = now
        if not self.on:
            self.stick = (0.0, 0.0)
            self.finish()
            self.words = "Off"
            return False
        state = self.read()
        if state is None:
            self.stick = (0.0, 0.0)
            self.finish()
            self.words = self.missing()
            return False
        right, up, fine, wider = state
        self.stick = right, up
        pan, tilt, zoom = bend(right), bend(up), bend(wider)
        if not pan and not tilt and not zoom:
            self.refused = False
            if self.push is not None and now - self.push["moved"] >= PAUSE:
                self.finish()
            if self.push is None:
                self.words = "Ready"
            return False
        if self.refused:
            return False                                     # once is enough; let go and push again
        if self.push is None and not self.begin(now):
            self.refused = True
            return False
        app = self.app
        if not app.command_allowed("play", notify=False, audit=False):
            self.finish()
            self.words, self.refused = "Locked: sign in to move lights", True
            return False
        names = self.chosen()
        if names != self.push["names"]:                      # another choice: another push
            self.finish()
            if not self.begin(now):
                self.refused = True
                return False
        self.push["moved"] = now
        reach = 65535 * passed / SPEEDS[self.settings["speed"]] * (FINE if fine else 1.0)
        self.move(pan * reach * (-1 if self.settings["turn_pan"] else 1), tilt * reach * (-1 if self.settings["turn_tilt"] else 1), zoom * reach / 257)
        return True

    def chosen(self):
        app = self.app
        if not app.programmer_selected.get():
            return ()
        fixtures = app.patch.fixtures
        return tuple(n for n in app.programmer_targets() if "Pan" in fixtures[n].channels or "Tilt" in fixtures[n].channels)[:MOST]

    def begin(self, now):
        import cue_playback
        app, names = self.app, self.chosen()
        if not names:
            self.words = "Choose moving lights first" if not app.programmer_selected.get() else "None of the chosen lights can move"
            return False
        if not app.command_allowed("play"):
            self.words = "Locked: sign in to move lights"
            return False
        self.push = {"names": names, "before": app.programmer_state(), "moved": now, "at": {}}
        app.dynamic_playback = None
        cue_playback.edit_begins(app)
        cue_playback.mark_overrides(app, names, ("Pan", "Tilt"))
        self.push["zoom"] = False                            # held by hand only once it was turned
        self.words = f"Moving {len(names)} light{'s' if len(names) != 1 else ''}"
        return True

    def move(self, pan, tilt, zoom=0.0):
        from enterprise_controls import read_attribute
        from fixture_attributes import set_position
        import cue_playback
        app, at = self.app, self.push["at"]
        for name in self.push["names"]:
            levels = app.patch.levels.get(name)
            if levels is None:
                continue
            for axis, step in (("Pan", pan), ("Tilt", tilt)):
                now = read_attribute(levels, axis) if step else None
                if now is None:
                    continue
                exact, written = at.get((name, axis), (now, now))
                if written != now:                           # a cue or another hand moved it meanwhile: from there
                    exact = now
                low, high = (app.movement_limits or {}).get(name, {}).get(axis, (0, 65535))
                exact = max(low, min(high, exact + step))
                set_position(app.patch, [name], axis, round(exact), app.movement_limits)
                at[name, axis] = exact, read_attribute(levels, axis)
            if zoom and "Zoom" in levels:
                exact, written = at.get((name, "Zoom"), (levels["Zoom"],) * 2)
                exact = max(0.0, min(255.0, (exact if written == levels["Zoom"] else levels["Zoom"]) + zoom))
                levels["Zoom"] = round(exact)
                at[name, "Zoom"] = exact, levels["Zoom"]
        if zoom and not self.push["zoom"]:
            self.push["zoom"] = True
            cue_playback.mark_overrides(app, self.push["names"], ("Zoom",))
        if app.transition is not None:
            cue_playback.hold_in_fade(app, self.push["names"], ("Pan", "Tilt", *(("Zoom",) if self.push["zoom"] else ())))

    def finish(self):
        """The push is over: one step to undo, and the pages show the new places."""
        push, self.push = self.push, None
        if push is None:
            return
        self.app.history.record(push["before"], self.app.programmer_state())
        self.app.refresh_table()
