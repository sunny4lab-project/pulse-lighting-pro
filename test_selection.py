import unittest

from patch_engine import Fixture, Patch
from selection import apply_tool, clone, clone_name, copy_values, free_address, pairs, patch_order, plan_clones

HEAD = {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Red": 4, "Green": 5, "Blue": 6}


def rig(count=6):
    patch = Patch()
    for i in range(count):
        patch.add(Fixture(f"Spot {i + 1}", 1, 1 + i * 10, 6, dict(HEAD), "Spots"))
    return patch


class SelectionToolTests(unittest.TestCase):
    pool = ["A", "B", "C", "D", "E", "F"]

    def test_tools_on_the_whole_pool(self):
        self.assertEqual(apply_tool("Odd", [], self.pool), ["A", "C", "E"])
        self.assertEqual(apply_tool("Even", [], self.pool), ["B", "D", "F"])
        self.assertEqual(apply_tool("First half", [], self.pool), ["A", "B", "C"])
        self.assertEqual(apply_tool("Second half", [], self.pool), ["D", "E", "F"])
        self.assertEqual(apply_tool("Outside in", [], self.pool), ["A", "F", "B", "E", "C", "D"])
        self.assertEqual(apply_tool("Centre out", [], self.pool), ["D", "C", "E", "B", "F", "A"])
        self.assertEqual(apply_tool("Reverse", [], self.pool), list("FEDCBA"))
        self.assertEqual(apply_tool("All", ["C"], self.pool), self.pool)
        self.assertEqual(apply_tool("None", ["C"], self.pool), [])

    def test_tools_refine_the_current_selection_and_keep_its_order(self):
        current = ["E", "B", "D", "A"]                 # picked in this order
        self.assertEqual(apply_tool("Odd", current, self.pool), ["E", "D"])
        self.assertEqual(apply_tool("Reverse", current, self.pool), ["A", "D", "B", "E"])
        self.assertEqual(apply_tool("Invert", current, self.pool), ["C", "F"])

    def test_odd_count_halves_share_the_middle_and_pairs_mirror(self):
        pool = list("ABCDE")
        self.assertEqual(apply_tool("First half", [], pool), ["A", "B", "C"])
        self.assertEqual(apply_tool("Second half", [], pool), ["C", "D", "E"])
        self.assertEqual(apply_tool("Outside in", [], pool), ["A", "E", "B", "D", "C"])
        self.assertEqual(pairs(pool), [("A", "E"), ("B", "D")])
        with self.assertRaises(ValueError):
            apply_tool("Sideways", [], pool)


class CloneTests(unittest.TestCase):
    def test_clone_copies_type_group_and_values_at_free_addresses(self):
        patch = rig(3)                                  # 1-6, 11-16, 21-26
        patch.set_level(["Spot 2"], "Red", 200)
        added = clone(patch, ["Spot 2"])
        self.assertEqual(added, [("Spot 2", "Spot 4")])
        copy = patch.fixtures["Spot 4"]
        self.assertEqual((copy.universe, copy.address, copy.group), (1, 27, "Spots"))   # 17-20 is too small
        self.assertEqual(copy.channels, patch.fixtures["Spot 2"].channels)
        self.assertEqual(patch.levels["Spot 4"]["Red"], 200)
        patch.set_level(["Spot 4"], "Red", 10)
        self.assertEqual(patch.levels["Spot 2"]["Red"], 200)       # independent copies

    def test_several_clones_and_names_without_numbers(self):
        patch = rig(2)
        patch.add(Fixture("Hazer", 1, 100, 2, {"Dimmer": 1, "Fan": 2}))
        added = clone(patch, ["Hazer", "Spot 1"], copies=2)
        self.assertEqual([name for _s, name in added], ["Spot 3", "Hazer copy", "Spot 4", "Hazer copy 2"])
        addresses = sorted((f.address, f.address + f.footprint) for f in patch.fixtures.values())
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(addresses, addresses[1:])))   # no overlaps
        self.assertEqual(clone_name(patch, "Spot 001"), "Spot 002")

    def test_clone_moves_to_the_next_universe_and_refuses_when_full(self):
        patch = Patch()
        patch.add(Fixture("Big 1", 1, 1, 300, {"Dimmer": 1}))
        clone(patch, ["Big 1"])
        self.assertEqual((patch.fixtures["Big 2"].universe, patch.fixtures["Big 2"].address), (2, 1))
        self.assertEqual(free_address(patch, 1, 10), (1, 301))
        with self.assertRaises(ValueError):
            plan_clones(patch, ["Big 1"], copies=64000)              # more than there are universes
        self.assertEqual(len(patch.fixtures), 2)                   # nothing added on refusal

    def test_copy_values_and_patch_order(self):
        patch = rig(3)
        patch.set_level(["Spot 1"], "Blue", 99)
        patch.set_level(["Spot 1"], "Pan", 10)
        copy_values(patch, "Spot 1", ["Spot 2", "Spot 3"], attributes=["Blue"])
        self.assertEqual([patch.levels[n]["Blue"] for n in ("Spot 2", "Spot 3")], [99, 99])
        self.assertEqual(patch.levels["Spot 2"]["Pan"], 128)
        self.assertEqual(patch_order(patch, ["Spot 3", "Spot 1"]), ["Spot 1", "Spot 3"])


if __name__ == "__main__":
    unittest.main()
