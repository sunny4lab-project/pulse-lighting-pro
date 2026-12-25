"""Validated individual fixture patch and frame rendering, independent of GUI."""
from dataclasses import dataclass

import fixture_pixels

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

    def add(self, fixture):
        f = fixture
        if not f.name or f.name in self.fixtures:
            raise ValueError("Fixture name must be unique")
        if not 1 <= f.universe <= 32768 or not 1 <= f.address <= 512 or not 1 <= f.footprint <= 513-f.address:
            raise ValueError("Invalid universe or footprint")
        try:
            fixture_pixels.check_channels(f.channels, f.footprint)
        except ValueError as error:
            raise ValueError(f"Unique verified offsets and dimmer required: {error}") from error
        if "Dimmer" not in f.channels:
            raise ValueError("Unique verified offsets and dimmer required")
        for other in self.fixtures.values():
            if other.universe==f.universe and f.address<other.address+other.footprint and other.address<f.address+f.footprint:
                raise ValueError("DMX address overlap")
        self.fixtures[f.name]=f
        # New fixtures start dark and centred (pan / tilt 50 %), like other lighting controllers,
        # so releasing blackout never swings a head to an end stop.
        self.levels[f.name]=fixture_pixels.start_levels(f.channels)

    def set_level(self, names, channel, value):
        if type(value) is not int or not 0<=value<=255:
            raise ValueError("DMX level must be 0–255")
        names=list(names)
        if any(n not in self.fixtures or channel not in self.levels[n] for n in names):
            raise ValueError("Unknown fixture or unsupported channel")
        for n in names:
            self.levels[n][channel]=value

    def group(self, name):
        return [f.name for f in self.fixtures.values() if name=="All" or f.group==name]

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
