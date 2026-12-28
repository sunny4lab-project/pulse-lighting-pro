"""Pixel looks: what the pixel map shows, kept with the show, and played on the lights by hand or by a cue.

A look is a pattern (or a picture), its speed, brightness, size and direction, which lights it covers and how they are laid out.
It only gives colours; how bright a light is stays with cues, masters and blackout. No Tk here."""
import math
import time

import pixel_engine
from dynamic_cues import PIXEL_EFFECTS

EFFECTS = ("Rainbow", "Gradient", "Horizontal chase", "Vertical chase", "Wave", "Ripple", "Audio pulse", pixel_engine.PICTURE, pixel_engine.VIDEO)
PATTERNS = EFFECTS[:-2]
DIRECTIONS, LAYOUTS = ("forward", "back", "bounce"), ("stage", "rows")
assert set(PATTERNS) == {*PIXEL_EFFECTS}
MOST = 256


def number(value, low, high, what):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"The {what} of a pixel look is out of range")
    return round(float(value), 4)


def check(look, fixtures):
    """A clean copy of a look; ValueError when it is not one. Lights that are gone are left out."""
    if not isinstance(look, dict):
        raise ValueError("Not a pixel look")
    name = look.get("name", "")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40 or not name.isprintable():
        raise ValueError("A look needs a name of 1 to 40 characters")
    if look.get("effect") not in EFFECTS or look.get("direction", "forward") not in DIRECTIONS or look.get("layout", "stage") not in LAYOUTS:
        raise ValueError("Unknown pattern, direction or layout")
    result = {"name": name.strip(), "effect": look["effect"], "speed": number(look.get("speed", .4), 0, 4, "speed"), "brightness": number(look.get("brightness", 1), 0, 1, "brightness"),
              "size": number(look.get("size", 1), .05, 1, "size"), "direction": look.get("direction", "forward"), "layout": look.get("layout", "stage")}
    lights = look.get("lights")
    if isinstance(lights, str) and 1 <= len(lights) <= 128 and lights.isprintable():
        result["lights"] = lights                            # a group, with everything inside it
    elif isinstance(lights, (list, tuple)):
        result["lights"] = [n for n in lights if isinstance(n, str) and n in fixtures]
    elif lights is not None:
        raise ValueError("Unknown lights in a pixel look")
    moved = look.get("moved", {})
    if not isinstance(moved, dict):
        raise ValueError("Unknown places in a pixel look")
    places = {n: [number(v, 0, 1, "place") for v in at] for n, at in moved.items() if n in fixtures and isinstance(at, (list, tuple)) and len(at) == 2}
    if places:
        result["moved"] = places
    if result["effect"] == pixel_engine.PICTURE:
        from show_project import validate_screen_image
        result["picture"] = validate_screen_image(look.get("picture"))
    if result["effect"] == pixel_engine.VIDEO:
        import pixel_video                                   # an older Pulse leaves such a look out and opens the rest of the show
        result["video"], result["prepared"] = pixel_video.check_path(look.get("video")), pixel_video.check_key(look.get("prepared"))
    return result


def check_all(data, fixtures, cues):
    """{"looks": [look], "cues": {"1:3": name}} as kept in the show file."""
    looks = [check(look, fixtures) for look in data.get("looks", [])]
    names = [look["name"].casefold() for look in looks]
    if len(looks) > MOST or len(names) != len(set(names)):
        raise ValueError(f"A show keeps up to {MOST} looks, each with a name of its own")
    known, started = {look["name"] for look in looks}, {}
    for key, name in data.get("cues", {}).items():
        bank, slot = (int(part) for part in str(key).split(":"))
        if (bank, slot) in cues and name in known:
            started[f"{bank}:{slot}"] = name
    return {"looks": looks, "cues": started}


def load(path, fixtures, cues):
    """From a saved show. Damaged looks are left out: they must never stop a show from opening."""
    from show_project import read_file
    data = read_file(path)
    raw = data.get("pixel_looks") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {"looks": [], "cues": {}}
    kept = []
    for look in raw.get("looks", []) if isinstance(raw.get("looks"), list) else []:
        try:
            clean = check(look, fixtures)
        except (ValueError, TypeError, KeyError):
            continue
        if clean["name"].casefold() not in {other["name"].casefold() for other in kept}:
            kept.append(clean)
    try:
        return check_all({"looks": kept, "cues": raw.get("cues", {})}, fixtures, cues)
    except (ValueError, TypeError, AttributeError):
        return {"looks": kept, "cues": {}}


def turned(direction, travelled):
    """Where the pattern is after ``travelled`` turns."""
    if direction == "back":
        return -travelled % 1
    if direction == "bounce":
        there = travelled % 2
        return min(there, 2 - there) % 1 if there != 1 else .9999
    return travelled % 1


class Player:
    """One look on its lights. ``layer`` is what the lighting engine asks for colours, with every frame."""

    def __init__(self, app, look, clock=time.monotonic):
        self.app, self.patch, self.clock = app, app.patch, clock
        self.look, self.travelled, self.last, self.by_cue, self.image, self.video = dict(look), 0.0, clock(), False, None, None
        if look["effect"] == pixel_engine.PICTURE:
            self.open_picture(look["picture"])
        elif look["effect"] == pixel_engine.VIDEO:
            self.open_video(look["video"], look["prepared"])
        self.gather()

    def gather(self):
        """The lights as the show has them now."""
        self.held = list(self.patch.fixtures.values())
        self.map = pixel_engine.PixelMap(self.patch, self.names())
        self.map.picture(self.image)
        self.map.video = self.video
        self.lay_out()

    def names(self):
        lights = self.look.get("lights")
        if lights is None:
            return list(self.patch.fixtures)
        return self.patch.group(lights) if isinstance(lights, str) else [n for n in lights if n in self.patch.fixtures]

    def lay_out(self):
        if self.look["layout"] == "stage":
            self.map.as_on_stage(self.app.positions)
        else:
            self.map.in_rows()
        for name, (x, y) in self.look.get("moved", {}).items():
            self.map.move(name, x, y)

    def open_picture(self, path):
        from PIL import Image
        with Image.open(path) as image:
            self.image = image.convert("RGB")
        self.look["picture"] = path

    def open_video(self, path, key):
        import pixel_video
        self.video = pixel_video.open_key(key)
        self.look.update(video=path, prepared=key)

    def now(self):
        """(pattern, where it is, how loud the sound is, brightness)."""
        now = self.clock()
        pace = self.look["speed"]
        if self.look["effect"] == pixel_engine.VIDEO:            # speed 1 is the speed it was filmed at; at the end it begins again
            pace /= self.video.seconds
        self.travelled = (self.travelled + min(1.0, max(0.0, now - self.last)) * pace) % 2
        self.last, self.map.size = now, self.look["size"]
        return self.look["effect"], turned(self.look["direction"], self.travelled), self.app.energy.get(), self.look["brightness"]

    def layer(self):
        return self.map.values(*self.now()) if self.ready() else {}

    def ready(self):
        """Is it still this show? Lights that were added or changed since are taken in."""
        if self.app.patch is not self.patch:
            return False
        if self.held != list(self.patch.fixtures.values()):      # the same objects compare at once
            self.gather()
        return True

    def into(self, look):
        """As ``layer``, for a rig whose look is worked out all at once (vector_look)."""
        if self.ready():
            self.map.into(look, *self.now())


class Colours:
    """Colours that stand still, for some lights: a palette as something a Fade can come from and go to (music_deck). ``rows``: {light:
    {channel: value}}; only lamp colours are taken, never a wheel or anything else."""

    def __init__(self, name, rows):
        import fixture_pixels
        self.name = name
        self.rows = {light: kept for light, row in rows.items() if (kept := {k: v for k, v in row.items() if fixture_pixels.is_colour(k)})}
        self._plan = None, None

    def layer(self):
        return self.rows

    def into(self, look):
        if self._plan[0] is not look:
            self._plan = look, look.pixel_plan(self.rows)
        look.put(self._plan[1])


class Fade:
    """From what the lights show now to another look, or to none, over the time of a cue.

    It is a list of (source, weight): looks that go on moving while they fade, or None for the colours below the pixel map (cues,
    programmer). A GO in the middle of a fade starts from the mixture of that moment, so nothing jumps. The engine asks it like a
    look (``layer``, ``into``); because it needs the colours below, light by light it asks ``parts`` and ``over``."""
    MOST = 8                                            # looks mixed at once; the faintest gives way when GO is pressed faster than looks fade

    def __init__(self, app, target, seconds, began=None, clock=time.monotonic):
        self.app, self.target, self.seconds, self.clock = app, target, max(0.0, seconds), clock
        self.began = clock() if began is None else began
        now = getattr(app, "pixel_layer", None)
        owner = getattr(now, "__self__", None)
        if isinstance(owner, Fade):
            held = [(source, weight) for source, weight in owner.weights() if weight > 0]
        else:
            held = [(owner if isinstance(owner, (Player, Colours)) else None, 1.0)]
        below = sum(weight for source, weight in held if source is None)
        held = [(source, weight) for source, weight in held if source is not None] + ([(None, below)] if below else [])
        if len(held) >= self.MOST:
            held.sort(key=lambda part: part[1])
            (_faint, little), rest = held[0], held[1:]
            held = [*rest[:-1], (rest[-1][0], rest[-1][1] + little)]
        self.held = held

    def progress(self):
        stopped = getattr(self.app, "hold_started", None)                      # Hold: the cue waits, and so does its look
        now = self.clock() if stopped is None else stopped
        if now < self.began:
            return 0.0                                                         # the delay of the cue
        return min(1.0, (now - self.began) / self.seconds) if self.seconds else 1.0

    def weights(self):
        done = self.progress()
        return [*((source, weight * (1.0 - done)) for source, weight in self.held), (self.target, done)]

    def moment(self):
        """The weights now; at the end the look takes over by itself."""
        found = [(source, weight) for source, weight in self.weights() if weight > 0]
        if len(found) == 1 and found[0][0] is self.target and getattr(self.app, "pixel_layer", None) == self.layer:
            self.app.pixel_layer = None if self.target is None else self.target.layer
        return found

    def parts(self):
        """[({light: {channel: value}}, weight)] for ``over``."""
        return [({} if source is None else source.layer(), weight) for source, weight in self.moment()]

    @staticmethod
    def over(parts, name, below):
        """The colours of one light; ``below``: its values without a pixel map."""
        mine = [(table.get(name, below), weight) for table, weight in parts]
        keys = dict.fromkeys(key for table, _weight in parts for key in table.get(name, ()) if key in below)
        result = {}
        for key in keys:
            total = 0.0
            for values, weight in mine:
                total += values.get(key, below[key]) * weight
            result[key] = min(255, max(0, round(total)))
        return result

    def layer(self):
        """As the layer of a look, over the values of the programmer."""
        parts, levels = self.parts(), self.app.patch.levels
        return {name: self.over(parts, name, levels[name]) for name in dict.fromkeys(n for table, _weight in parts for n in table) if name in levels}

    def into(self, look):
        """As ``over``, for all lights at once (vector_look): the same numbers."""
        np = pixel_engine.np
        below = [kind.values.copy() for kind in look.kinds]
        sums = [np.zeros(table.shape) for table in below]
        for source, weight in self.moment():
            for kind, table in zip(look.kinds, below):
                kind.values[:] = table
            if source is not None:
                source.into(look)
            for kind, total in zip(look.kinds, sums):
                total += kind.values * weight
        for kind, total, table in zip(look.kinds, sums, below):
            kind.values[:] = np.rint(total)


def play(app, look):
    """Put a look on the lights. ValueError when it cannot be."""
    try:
        player = Player(app, look)
    except (OSError, ImportError, KeyError) as error:
        raise ValueError(f"That picture cannot be opened: {error}") from error
    if not player.map.names:
        raise ValueError("None of these lights has red, green and blue")
    app.pixel_player, app.pixel_layer = player, player.layer
    return player


def stop(app):
    player, layer = getattr(app, "pixel_player", None), getattr(app, "pixel_layer", None)
    if isinstance(getattr(layer, "__self__", None), Fade) or player is not None and layer == player.layer:
        app.pixel_layer = None
    app.pixel_player = None


def recorded(app, key):
    """A cue is recorded: it begins the look that runs now, when that one is kept with the show."""
    player = getattr(app, "pixel_player", None)
    name = player.look["name"] if player is not None else None
    key = f"{key[0]}:{key[1]}"
    if any(look["name"] == name for look in app.pixel_looks["looks"]):
        app.pixel_looks["cues"][key] = name
    else:
        app.pixel_looks["cues"].pop(key, None)


def follow(app, names, gone=()):
    """Lights got new names ({old: new}) or were taken out."""
    for look in app.pixel_looks["looks"]:
        if isinstance(look.get("lights"), list):
            look["lights"] = [names.get(n, n) for n in look["lights"] if n not in gone]
        if "moved" in look:
            look["moved"] = {names.get(n, n): at for n, at in look["moved"].items() if n not in gone}


def fading(app):
    fade = getattr(getattr(app, "pixel_layer", None), "__self__", None)
    return isinstance(fade, Fade) and fade.progress() < 1


def held(app, offset):
    """Hold was released after so many seconds: a look that was fading goes on from where it stood."""
    fade = getattr(getattr(app, "pixel_layer", None), "__self__", None)
    if isinstance(fade, Fade):
        fade.began += offset


def cue_started(app, key, seconds=0.0, began=None):
    """GO on a cue: its look fades in over the time of the cue; a look that an earlier cue began fades out when this one has none. One
    started by hand goes on. A cue with the look that runs already lets it run on: no restart."""
    name = app.pixel_looks["cues"].get(f"{key[0]}:{key[1]}")
    look = next((look for look in app.pixel_looks["looks"] if look["name"] == name), None) if name else None
    running = getattr(app, "pixel_player", None)
    if look is not None:
        if running is not None and running.look == look and app.pixel_layer is not None:
            running.by_cue = True
            return
        fade = Fade(app, None, seconds, began)                   # from what is there now, before the new look takes its place
        try:
            fade.target = play(app, look)
        except ValueError:
            if running is None:
                stop(app)
                return
            app.pixel_player = None                              # its picture is gone: the old look ends as softly
        else:
            fade.target.by_cue = True
    elif getattr(running, "by_cue", False):
        fade, app.pixel_player = Fade(app, None, seconds, began), None
    else:
        return
    if fade.progress() < 1:
        app.pixel_layer = fade.layer
    elif fade.target is None:
        app.pixel_layer = None
