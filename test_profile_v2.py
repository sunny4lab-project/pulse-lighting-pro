"""Versioned (v2) profile for the owner's 19-channel moving heads, built from the corrected show."""
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import profile_library
import rdm_import
from fixture_intelligence import validate_profile

BUNDLED = profile_library.bundled_directory()
V2 = BUNDLED.parent / "owner_profiles" / "Betopper Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM0740D copy 19CH RDM 009B-0001-P1 v2.json"
OWNER = Path("/mnt/user-data/uploads/.config/PulseLightingPro/fixture_profiles")
SHOW = Path("/mnt/user-data/uploads/Documents/Light-Preset-corrected.json")


def v2():
    return validate_profile(json.loads(V2.read_text(encoding="utf-8")))


class VersionedProfileTests(unittest.TestCase):
    def test_mapping_is_the_corrected_show_and_guesses_nothing(self):
        profile = v2()
        self.assertEqual(profile["revision"], 2)
        self.assertEqual((profile["channels"]["Red"], profile["channels"]["Green"], profile["channels"]["Blue"],
                          profile["channels"]["White"]), (9, 10, 11, 12))
        self.assertEqual(profile["channels"]["Unassigned ch 8"], 8)
        self.assertNotIn("8", profile["ranges"])          # no documented function: nothing invented
        self.assertNotIn("Linear CTO", profile["channels"])
        self.assertEqual(sorted(profile["channels"].values()), list(range(1, 20)))
        if SHOW.exists():
            show = json.loads(SHOW.read_text(encoding="utf-8"))
            for fixture in show["fixtures"]:
                self.assertEqual(fixture["channels"], profile["channels"])

    def test_only_the_same_rdm_model_and_personality_match(self):
        profile = v2()
        same = {"manufacturer_id": 155, "model_id": 1, "personality_index": 1, "footprint": 19}
        self.assertEqual(rdm_import.matching_profiles(same, [profile]), (profile,))
        for other in (dict(same, model_id=2), dict(same, manufacturer_id=156), dict(same, personality_index=2),
                      dict(same, footprint=16)):
            self.assertEqual(rdm_import.matching_profiles(other, [profile]), ())

    def test_with_the_original_both_are_offered_and_the_operator_chooses(self):
        v1 = validate_profile(dict(v2(), channels={**{k: v for k, v in v2()["channels"].items()
                                                       if k not in ("Unassigned ch 8", "Red", "Green", "Blue", "White")},
                                                    "Red": 8, "Green": 9, "Blue": 10, "White": 11, "Linear CTO": 12},
                                   revision=1))
        responder = {"manufacturer_id": 155, "model_id": 1, "personality_index": 1, "footprint": 19}
        self.assertEqual(len(rdm_import.matching_profiles(responder, [v1, v2()])), 2)

    def test_saving_v2_keeps_the_original_files_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            if OWNER.is_dir():
                for path in OWNER.glob("*.json"):
                    shutil.copy2(path, folder / path.name)
            before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.json")}
            replaced = []
            target = profile_library.save_profile(v2(), folder, replaced)
            self.assertTrue(target.name.endswith(" v2.json"))
            self.assertEqual(replaced, [])
            after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.json")}
            self.assertEqual({k: after[k] for k in before}, before)
            self.assertFalse((folder / "superseded").exists())

    def test_not_in_the_example_library_so_rdm_suggestions_do_not_change(self):
        profiles, problems = profile_library.load_profiles([BUNDLED])
        self.assertEqual(problems, [])
        self.assertNotIn(2, [p.get("revision") for p in profiles])

    def test_installer_adds_one_file_and_never_replaces(self):
        import install_owner_profile
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            if OWNER.is_dir():
                for path in OWNER.glob("*.json"):
                    shutil.copy2(path, folder / path.name)
            before = {p.name: p.read_bytes() for p in folder.glob("*.json")}
            self.assertEqual(install_owner_profile.install(folder), [(V2.name, "installed")])
            self.assertEqual(install_owner_profile.install(folder), [(V2.name, "already installed")])
            (folder / V2.name).write_text("{}", encoding="utf-8")
            self.assertIn("left unchanged", install_owner_profile.install(folder)[0][1])
            self.assertEqual((folder / V2.name).read_text(encoding="utf-8"), "{}")
            self.assertEqual({k: (folder / k).read_bytes() for k in before}, before)
            loaded, problems = profile_library.load_profiles([folder])
            self.assertTrue(problems)                    # the broken stand-in is reported, never guessed


if __name__ == "__main__":
    unittest.main()
