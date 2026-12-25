from itertools import islice
import capacity
from group_paths import inside
from patch_engine import Patch, Fixture

class EnterprisePatch(Patch):
    MAX_UNIVERSES = capacity.UNIVERSES

    def add(self, fixture):
        if not 1 <= fixture.universe <= self.MAX_UNIVERSES:
            raise ValueError(f"Universe must be 1–{self.MAX_UNIVERSES}")
        super().add(fixture)

    def bulk_add(self, prefix, count, footprint, channels, group="All", start_universe=1):
        if not prefix.strip() or type(count) is not int or count < 1 or not 1 <= footprint <= capacity.SLOTS:
            raise ValueError("Invalid bulk fixture request")
        if not 1 <= start_universe <= self.MAX_UNIVERSES:
            raise ValueError("Invalid start universe")
        used, staged = capacity.occupancy(self.fixtures.values()), []
        u, a, serial = start_universe, 1, 1
        for _ in range(count):
            u, a = capacity.free_place(used, footprint, u, a)
            while f"{prefix} {serial:03d}" in self.fixtures:
                serial += 1
            staged.append(Fixture(f"{prefix} {serial:03d}", u, a, footprint, dict(channels), group))
            serial += 1
            used.setdefault(u, bytearray(capacity.SLOTS))[a - 1:a - 1 + footprint] = b"\1" * footprint
            a += footprint
            if a > capacity.SLOTS:
                u, a = u + 1, 1
        self.add_many(staged)
        return [f.name for f in staged]

    def remove(self, names):
        names = set(names)
        if not names.issubset(self.fixtures):
            raise ValueError("Unknown fixture")
        for n in names:
            del self.fixtures[n]
            del self.levels[n]

    def add_many(self, fixtures):
        fixtures = list(fixtures)
        if any(not 1 <= f.universe <= self.MAX_UNIVERSES for f in fixtures):
            raise ValueError(f"Universe must be 1–{self.MAX_UNIVERSES}")
        super().add_many(fixtures)

    def search(self, query="", group="", universe=None, page=0, size=64):
        if page < 0 or not 1 <= size <= 256:
            raise ValueError("Invalid page")
        if not query and not group and universe is None:
            return len(self.fixtures), list(islice(self.fixtures.values(),page*size,(page+1)*size))
        q = query.casefold()
        matches = [f for f in self.fixtures.values()
                   if q in f.name.casefold() and (not group or inside(f.group, group))
                   and (universe is None or f.universe == universe)]
        return len(matches), matches[page*size:(page+1)*size]
