import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from enterprise_pool import EnterprisePatch, Fixture
from patch_exchange import apply_patch, read_patch, write_patch


class PatchExchangeTests(unittest.TestCase):
    def setUp(self):
        self.patch = EnterprisePatch()
        self.patch.add(Fixture("Head", 1, 1, 16, {"Dimmer": 1, "Pan": 2}, "Front"))
        self.patch.add(Fixture("Other", 1, 17, 16, {"Dimmer": 1}, "Rear"))

    def test_round_trip_all_formats(self):
        with TemporaryDirectory() as directory:
            for extension in (".json", ".csv", ".tsv"):
                with self.subTest(extension=extension):
                    path = Path(directory) / ("patch" + extension)
                    write_patch(path, self.patch.fixtures)
                    self.assertEqual(read_patch(path, {}), self.patch.fixtures)

    def test_bulk_update_and_matching_are_simulation_only(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "patch.csv"
            path.write_text("name,universe,address,group,profile\n"
                            "Head,1,33,Choir,Manual Head\n"
                            "New,1,1,Front,Manual Head\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "No exact profile match"):
                read_patch(path, {})
            profile = {"footprint": 16, "channels": {"Dimmer": 1, "Pan": 6}}
            incoming = read_patch(path, {"manual head": profile})
            self.patch.blackout = False
            self.patch.set_level(["Head"], "Dimmer", 200)
            apply_patch(self.patch, incoming)
            self.assertEqual(self.patch.group("Choir"), ["Head"])
            self.assertEqual(self.patch.fixtures["Head"].address, 33)
            self.assertEqual(self.patch.levels["Head"]["Dimmer"], 200)
            self.assertEqual(self.patch.frames()[1][32], 0)
            self.assertTrue(self.patch.simulation_only)

    def test_conflict_cannot_partially_apply(self):
        before = self.patch.fixtures.copy()
        with self.assertRaisesRegex(ValueError, "Universe 1, slot 17: Head overlaps Other"):
            apply_patch(self.patch, {"Head": Fixture("Head", 1, 16, 16, {"Dimmer": 1, "Pan": 2})})
        self.assertEqual(self.patch.fixtures, before)
        self.assertFalse(self.patch.simulation_only)
        with self.assertRaisesRegex(ValueError, "cannot remove existing attributes"):
            apply_patch(self.patch, {"Head": Fixture("Head", 1, 1, 16, {"Dimmer": 1})})
        self.assertEqual(self.patch.fixtures, before)

    def test_invalid_channel_maps_and_address_ranges(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "patch.json"
            for address, channels in ((512, {"Dimmer": 1}), (1, {"Dimmer": 1, "Pan": 1}),
                                      (True, {"Dimmer": 1})):
                with self.subTest(address=address, channels=channels):
                    path.write_text(json.dumps({"format": "pulse-fixture-patch-v1", "fixtures": [
                        {"name": "Head", "universe": 1, "address": address, "footprint": 16,
                         "channels": channels, "approved_for_output": True}
                    ]}), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "Fixture row 1"):
                        read_patch(path, {})
