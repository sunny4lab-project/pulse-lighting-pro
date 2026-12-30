"""One hand on the chosen lights: what a person drags is seen at once, and is one step to undo. No widgets here (they are in aim_colour.py).

  Aim    every head goes the same way from its own place, so a fan stays a fan; or all to one direction; or all to one spot of the stage;
  Tint   one colour, made with every lamp a light has. Its white lamp takes part: with the white left on, blue would come out pale;
  Level  the brightness.
As for every other hand on the lights: the permission to play, the movement limits, held until Release. A blackout or output is never touched."""
from enterprise_controls import read_attribute
from fixture_attributes import set_attributes, set_position

LIVE = 256                                                  # up to so many lights follow the finger; more change when it lets go


class Hand:
    keys = ()

    def __init__(self, app):
        self.app, self.names, self.before, self.changed = app, (), None, False

    @property
    def busy(self):
        return self.before is not None

    def able(self, name):
        return bool(set(self.keys) & set(self.app.patch.levels[name]))

    def targets(self):
        """The chosen lights this hand can do something with; without a choice all of them, as with every other control."""
        if not hasattr(self.app, "programmer_selected"):
            return ()                                        # the console is still being built
        return tuple(n for n in self.app.programmer_targets() if self.able(n))

    def begin(self):
        """False when there is nothing to change or the person may not."""
        import cue_playback
        self.finish()
        app, names = self.app, self.targets()
        if not names or not app.command_allowed("play"):
            return False
        self.names, self.before, self.changed = names, app.programmer_state(), False
        app.dynamic_playback = None
        cue_playback.edit_begins(app)
        self.start()
        return True

    def start(self):
        pass

    def wrote(self, name, keys):
        import cue_playback
        app = self.app
        cue_playback.mark_overrides(app, [name], keys)
        if app.transition is not None:
            cue_playback.hold_in_fade(app, [name], keys)
        self.changed = True

    def finish(self):
        """The finger lets go: one step to undo."""
        before, self.before = self.before, None
        if before is not None and self.changed:
            self.app.history.record(before, self.app.programmer_state())
            self.app.refresh_table()


class Aim(Hand):
    keys = ("Pan", "Tilt")

    def start(self):
        levels = self.app.patch.levels
        self.places = {n: (read_attribute(levels[n], "Pan"), read_attribute(levels[n], "Tilt")) for n in self.names}

    def put(self, name, pan, tilt):
        app, levels = self.app, self.app.patch.levels.get(name)
        if levels is None:
            return
        for axis, value in (("Pan", pan), ("Tilt", tilt)):
            if value is not None and axis in levels:
                value = max(0, min(65535, round(value)))
                if value != read_attribute(levels, axis):
                    set_position(app.patch, [name], axis, value, app.movement_limits)
                    self.wrote(name, (axis,))

    def by(self, pan, tilt):
        """So far from where each head stood when the drag began; back at the start of the drag every head is back too."""
        for name, (was_pan, was_tilt) in self.places.items():
            self.put(name, None if was_pan is None else was_pan + pan, None if was_tilt is None else was_tilt + tilt)

    def to(self, pan, tilt):
        for name in self.names:
            self.put(name, pan, tilt)

    def at(self, spot):
        """All to one spot of the stage, (across, deep, height) in metres. Returns {name: why not}."""
        import stage_teach
        left = {}
        for name in self.names:
            try:
                self.put(name, *stage_teach.aim_at(self.app, name, spot))
            except ValueError as error:                      # AimError is one
                left[name] = str(error)
        return left


class Tint(Hand):
    keys = ("Red", "Green", "Blue")

    def able(self, name):
        import color_mix
        return color_mix.can(self.app.patch.levels[name], "All lamps")

    def mode(self):
        """The setting "Color picker uses" holds; only its Automatic means here that the white lamp takes part as well."""
        mode = self.app.color_mixing.get()
        return "All lamps" if mode == "Automatic" else mode

    def to(self, rgb):
        """How many of the lights can make this colour: a light with only warm and cool white cannot make blue."""
        import color_mix
        mode, app, able = self.mode(), self.app, 0
        for name in self.names:
            levels = app.patch.levels.get(name)
            if levels is None:
                continue
            row = color_mix.mix(levels, rgb, mode)
            able += bool(row)
            row = {k: v for k, v in row.items() if k in levels and levels[k] != v}
            if row:
                set_attributes(app.patch, [name], row)
                self.wrote(name, tuple(row))
        return able

    def now(self):
        """(r, g, b) of the first chosen light that can, and whether the others differ."""
        import color_mix
        seen = []
        for name in self.targets()[:LIVE]:
            seen.append(color_mix.seen(self.app.patch.levels[name]))
        return (seen[0], len(set(seen)) > 1) if seen else (None, False)


class Level(Hand):
    keys = ("Dimmer",)

    def to(self, value):
        value = max(0, min(255, round(value)))
        for name in self.names:
            if self.app.patch.levels.get(name, {}).get("Dimmer", value) != value:
                set_attributes(self.app.patch, [name], {"Dimmer": value})
                self.wrote(name, ("Dimmer",))

    def now(self):
        values = [self.app.patch.levels[n]["Dimmer"] for n in self.targets()[:LIVE]]
        return (values[0], len(set(values)) > 1) if values else (None, False)
