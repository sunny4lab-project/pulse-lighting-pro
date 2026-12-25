from itertools import islice
from fixture_pixels import start_levels
from patch_engine import Patch, Fixture

class EnterprisePatch(Patch):
    MAX_UNIVERSES = 256

    def add(self, fixture):
        if not 1 <= fixture.universe <= self.MAX_UNIVERSES:
            raise ValueError("Universe must be 1–256")
        super().add(fixture)

    def bulk_add(self, prefix, count, footprint, channels, group="All", start_universe=1):
        if not prefix.strip() or not 1 <= count <= 131072 or not 1 <= footprint <= 512:
            raise ValueError("Invalid bulk fixture request")
        if not 1 <= start_universe <= self.MAX_UNIVERSES:
            raise ValueError("Invalid start universe")
        occupied = [bytearray(512) for _ in range(self.MAX_UNIVERSES)]
        for f in self.fixtures.values():
            occupied[f.universe-1][f.address-1:f.address-1+f.footprint] = bytes([1])*f.footprint
        staged = []
        u, a, serial = start_universe-1, 0, 1
        for _ in range(count):
            while u < self.MAX_UNIVERSES:
                if a+footprint > 512:
                    u, a = u+1, 0
                    continue
                if not any(occupied[u][a:a+footprint]):
                    break
                a += 1
            if u == self.MAX_UNIVERSES:
                raise ValueError("Insufficient DMX capacity; no fixtures added")
            while f"{prefix} {serial:03d}" in self.fixtures:
                serial += 1
            name = f"{prefix} {serial:03d}"
            serial += 1
            f = Fixture(name,u+1,a+1,footprint,dict(channels),group)
            staged.append(f)
            occupied[u][a:a+footprint] = bytes([1])*footprint
            a += footprint
        # Validate profile before committing; allocation already guarantees no overlaps.
        validator = Patch()
        validator.add(staged[0])
        for f in staged:
            self.fixtures[f.name] = f
            self.levels[f.name] = start_levels(f.channels)   # dark, centred
        return [f.name for f in staged]

    def remove(self, names):
        names = set(names)
        if not names.issubset(self.fixtures):
            raise ValueError("Unknown fixture")
        for n in names:
            del self.fixtures[n]
            del self.levels[n]

    def search(self, query="", group="", universe=None, page=0, size=64):
        if page < 0 or not 1 <= size <= 256:
            raise ValueError("Invalid page")
        if not query and not group and universe is None:
            return len(self.fixtures), list(islice(self.fixtures.values(),page*size,(page+1)*size))
        q = query.casefold()
        matches = [f for f in self.fixtures.values()
                   if q in f.name.casefold() and (not group or f.group == group)
                   and (universe is None or f.universe == universe)]
        return len(matches), matches[page*size:(page+1)*size]
