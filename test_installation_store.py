import json
import tempfile
import unittest
from pathlib import Path

import installation_store
from installation_output import Installation
from patch_engine import Fixture, Patch


def reviewed_config():
    return {
        "fixtures": [{
            "entry": {"name": "Front", "universe": 1, "address": 17, "group": "All",
                      "profile": {"model": "Head", "manufacturer": "Maker", "footprint": 2,
                                  "channels": {"Dimmer": 1, "Pan": 2}},
                      "safe_slots": [0, 128], "movement_limits": {"Pan": [64, 192]},
                      "channel_limits": {}},
            "chart": "Manual, two-channel mode",
            "ranges": {"Dimmer": [0, 255], "Pan": [64, 192]},
        }],
        "routes": {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}},
    }


class InstallationStoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "installation.json"
        self.patch = Patch()
        self.patch.add(Fixture("Front", 1, 17, 2, {"Dimmer": 1, "Pan": 2}, "All"))

    def tearDown(self):
        self.folder.cleanup()

    def test_remembered_configuration_round_trips_and_still_validates(self):
        config = reviewed_config()
        Installation(self.patch, config)
        installation_store.remember(config, self.path)
        restored = installation_store.load_remembered(self.path)
        self.assertEqual(restored, config)
        self.assertEqual(Installation(self.patch, restored).routes, config["routes"])
        self.assertTrue(self.patch.blackout)

    def test_missing_or_corrupt_store_restores_nothing(self):
        self.assertIsNone(installation_store.load_remembered(self.path))
        self.path.write_text("{not json")
        self.assertIsNone(installation_store.load_remembered(self.path))
        self.path.write_text(json.dumps({"fixtures": "wrong"}))
        self.assertIsNone(installation_store.load_remembered(self.path))

    def test_changed_patch_rejects_the_remembered_configuration(self):
        installation_store.remember(reviewed_config(), self.path)
        moved = Patch()
        moved.add(Fixture("Front", 1, 33, 2, {"Dimmer": 1, "Pan": 2}, "All"))
        with self.assertRaises(ValueError):
            Installation(moved, installation_store.load_remembered(self.path))

    def test_oversized_file_is_refused(self):
        self.path.write_bytes(b" " * (installation_store.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            installation_store.read_config(self.path)

    def test_write_is_atomic_and_leaves_no_temporary_files(self):
        installation_store.write_config(reviewed_config(), self.path)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["installation.json"])


if __name__ == "__main__":
    unittest.main()
