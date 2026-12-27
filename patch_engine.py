"""Validated individual fixture patch and frame rendering, independent of GUI."""
from dataclasses import dataclass

import capacity
import fixture_pixels
from group_paths import inside

@dataclass(frozen=True)
class Fixture:
    name: str
    universe: int
    address: int
    footprint: int
    channels: dict
    group: str = "All"

class Patch:
    def __init__(self):
        self.fixtures = {}
        self.levels = {}
        self.blackout = True
        self.simulation_only = False
        self.favorite_cues = set()
        self.dynamic_cues = {}
        self.show_favorites = {}
        self.rdm_fixtures = {}       # name -> RDM import record and channel mapping confirmation
        self.show_profiles = []      # the profiles that came with the show file (show_profiles.py)

    def add(self, fixture):
        self.add_many([fixture])

    def add_many(self, fixtures):
        """Add all or none. The addresses in use are looked up once, so thousands of lights take as long per light as a few."""
        fixtures, names, seen = list(fixtures), set(self.fixtures), {}
        if len(fixtures) == 1:                               # one light: compare directly, without building the maps
            f = fixtures[0]
            self._check(f, names, seen)
            for other in self.fixtures.values():
                if other.universe==f.universe and f.address<other.address+other.footprint and other.address<f.address+f.footprint:
                    raise ValueError("DMX address overlap")
        else:
            used = capacity.occupancy(self.fixtures.values(), {f.universe for f in fixtures})
            for f in fixtures:
                self._check(f, names, seen)
                names.add(f.name)
                line, first = used.setdefault(f.universe, bytearray(capacity.SLOTS)), f.address-1
                if any(line[first:first+f.footprint]):
                    raise ValueError("DMX address overlap")
                line[first:first+f.footprint] = b"\1"*f.footprint
        # New fixtures start dark and centred (pan / tilt 50 %), like other lighting controllers,
        # so releasing blackout never swings a head to an end stop.
        for f in fixtures:
            self.fixtures[f.name]=f
            self.levels[f.name]=fixture_pixels.start_levels(f.channels)

    @staticmethod
    def _check(f, names, seen):
        if not f.name or f.name in names:
            raise ValueError("Fixture name must be unique")
        if not 1 <= f.universe <= capacity.UNIVERSES or not 1 <= f.address <= 512 or not 1 <= f.footprint <= 513-f.address:
            raise ValueError("Invalid universe or footprint")
        kind=(f.footprint,tuple(f.channels.items())) if isinstance(f.channels,dict) else None
        if kind is not None and kind in seen:                # the same channel map as a light before it
            return
        try:
            fixture_pixels.check_channels(f.channels, f.footprint)
        except ValueError as error:
            raise ValueError(f"Unique verified offsets and dimmer required: {error}") from error
        if "Dimmer" not in f.channels:
            raise ValueError("Unique verified offsets and dimmer required")
        seen[kind]=True

    def set_level(self, names, channel, value):
        if type(value) is not int or not 0<=value<=255:
            raise ValueError("DMX level must be 0–255")
        names=list(names)
        if any(n not in self.fixtures or channel not in self.levels[n] for n in names):
            raise ValueError("Unknown fixture or unsupported channel")
        for n in names:
            self.levels[n][channel]=value

    def group(self, name):
        return [f.name for f in self.fixtures.values() if name=="All" or inside(f.group,name)]

    def frames(self):
        result={}
        for n,f in self.fixtures.items():
            frame=result.setdefault(f.universe,bytearray(512))
            levels=self.levels[n]
            if fixture_pixels.layout(f.channels) is not None:
                levels=dict(levels)
                fixture_pixels.merge(levels,fixture_pixels.layout(f.channels))
                levels=fixture_pixels.physical(levels,0 if self.blackout else levels["Dimmer"],f.channels)
            for k,offset in fixture_pixels.real_channels(f.channels).items():
                frame[f.address+offset-2]=0 if self.blackout and k=="Dimmer" else levels[k]
        return result
