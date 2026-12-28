"""Fixture profile library, format readers and matching."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from fixture_catalog import Entry, bundled_entries, load_catalog, rank, search, suggestion, verified_profiles
from fixture_formats import ProfileFormatError, gdtf_profiles, ofl_profiles, qxf_profiles, read_profile_file
from fixture_intelligence import validate_profile
from profile_library import profile_for_rdm, save_profile

OFL = {
    "name": "Test Spot 300", "categories": ["Moving Head"], "rdm": {"modelId": 7},
    "availableChannels": {
        "Pan": {"fineChannelAliases": ["Pan fine"], "capability": {"type": "Pan", "angleStart": "0deg",
                                                                      "angleEnd": "540deg"}},
        "Tilt": {"fineChannelAliases": ["Tilt fine"], "capability": {"type": "Tilt"}},
        "Dimmer": {"capability": {"type": "Intensity"}},
        "Red": {"capability": {"type": "ColorIntensity", "color": "Red"}},
        "Shutter": {"capabilities": [{"dmxRange": [0, 9], "type": "ShutterStrobe", "shutterEffect": "Closed"},
                                     {"dmxRange": [10, 255], "type": "ShutterStrobe", "shutterEffect": "Strobe"}]},
        "Green": {"capability": {"type": "Generic"}},          # named like a colour, declared generic
        "Macro": {"capabilities": [{"dmxRange": [0, 127], "type": "Effect"},
                                   {"dmxRange": [128, 255], "type": "Intensity"}]},
    },
    "modes": [
        {"name": "Standard", "rdmPersonalityIndex": 1,
         "channels": ["Pan", "Pan fine", "Tilt", "Tilt fine", "Dimmer", "Red", "Shutter", "Green", "Macro", None]},
        {"name": "No dimmer", "channels": ["Pan", "Tilt", "Red"]},
        {"name": "Matrix", "channels": ["Dimmer", {"insert": "matrixChannels"}]},
    ],
}
MANUFACTURERS = {"testco": {"name": "TestCo", "rdmId": 0x1234}}

QXF = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE FixtureDefinition>
<FixtureDefinition xmlns="http://www.qlcplus.org/FixtureDefinition">
 <Manufacturer>QCo</Manufacturer><Model>Par 7</Model><Type>Color Changer</Type>
 <Channel Name="Master" Preset="IntensityMasterDimmer"/>
 <Channel Name="R" Preset="IntensityRed"/>
 <Channel Name="G"><Group Byte="0">Intensity</Group><Colour>Green</Colour></Channel>
 <Channel Name="B" Preset="IntensityBlue"/>
 <Channel Name="Strobe" Preset="ShutterStrobeSlowFast"/>
 <Channel Name="Programs"><Group Byte="0">Effect</Group>
  <Capability Min="0" Max="9">No function</Capability><Capability Min="10" Max="255">Auto program</Capability>
 </Channel>
 <Channel Name="Speed"><Group Byte="0">Speed</Group></Channel>
 <Mode Name="7 Channel">
  <Channel Number="0">Master</Channel><Channel Number="1">R</Channel><Channel Number="2">G</Channel>
  <Channel Number="3">B</Channel><Channel Number="4">Strobe</Channel><Channel Number="5">Programs</Channel>
  <Channel Number="6">Speed</Channel>
 </Mode>
 <Mode Name="3 Channel">
  <Channel Number="0">R</Channel><Channel Number="1">G</Channel><Channel Number="2">B</Channel>
 </Mode>
</FixtureDefinition>"""

GDTF = """<?xml version="1.0" encoding="UTF-8"?>
<GDTF DataVersion="1.2"><FixtureType Name="Wash 12" LongName="Wash 12 Zoom" Manufacturer="GCo">
 <DMXModes><DMXMode Name="Std" Geometry="Body"><DMXChannels>
  <DMXChannel DMXBreak="1" Offset="1,2" Geometry="Yoke"><LogicalChannel Attribute="Pan"/></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="3,4" Geometry="Head"><LogicalChannel Attribute="Tilt"/></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="5" Geometry="Beam"><LogicalChannel Attribute="Dimmer"/></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="6" Geometry="Beam"><LogicalChannel Attribute="ColorAdd_R"/></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="7" Geometry="Beam"><LogicalChannel Attribute="Zoom"/></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="8" Geometry="Base"><LogicalChannel Attribute="Control1"/></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="None" Geometry="Beam"><LogicalChannel Attribute="Dimmer"/></DMXChannel>
 </DMXChannels></DMXMode></DMXModes>
 <Protocols><FTRDM ManufacturerID="0x0ABC" DeviceModelID="0x0011">
  <SoftwareVersionID Value="1"><DMXPersonality Value="0x0001" DMXMode="Std"/></SoftwareVersionID>
 </FTRDM></Protocols>
</FixtureType></GDTF>"""


def gdtf_bytes(text=GDTF):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("description.xml", text)
    return buffer.getvalue()


def by_offset(profile):
    return {offset: name for name, offset in profile["channels"].items()}


class FormatTests(unittest.TestCase):
    def test_open_fixture_library(self):
        profiles, skipped = ofl_profiles(OFL, "testco", MANUFACTURERS)
        # A light without a dimmer channel gets a calculated one; only a matrix whose segments are not described is left out.
        self.assertEqual([p["meta"]["mode"] for p in profiles], ["Standard", "No dimmer"])
        self.assertEqual(profiles[1]["profile"]["channels"]["Dimmer"], 0)
        self.assertEqual([name for name, _why in skipped], ["Matrix"])
        item = profiles[0]
        self.assertEqual(by_offset(item["profile"]), {1: "Pan", 2: "PanFine", 3: "Tilt", 4: "TiltFine", 5: "Dimmer",
                                                      6: "Red", 7: "Shutter", 8: "Green (ch 8)", 9: "Macro",
                                                      10: "Unused 10"})
        meta = item["meta"]
        self.assertEqual((meta["rdm_manufacturer_id"], meta["rdm_model_id"], meta["rdm_personality"]),
                         (0x1234, 7, 1))
        self.assertEqual((meta["kind"], meta["mode"], item["profile"]["manufacturer"]), ("moving", "Standard", "TestCo"))
        validate_profile(item["profile"])

    def test_qlc_plus(self):
        profiles, skipped = qxf_profiles(QXF)
        self.assertEqual(skipped, [])
        self.assertEqual(profiles[1]["profile"]["channels"], {"Red": 1, "Green": 2, "Blue": 3, "Dimmer": 0})
        self.assertEqual(by_offset(profiles[0]["profile"]), {1: "Dimmer", 2: "Red", 3: "Green", 4: "Blue",
                                                             5: "Strobe", 6: "Programs", 7: "Speed"})
        self.assertEqual(profiles[0]["meta"]["kind"], "static")
        self.assertEqual(profiles[0]["profile"]["ranges"], {"6": [[0, 9, "No function"], [10, 255, "Auto program"]]})

    def test_gdtf(self):
        profiles, skipped = gdtf_profiles(gdtf_bytes())
        self.assertEqual(skipped, [])
        profile, meta = profiles[0]["profile"], profiles[0]["meta"]
        self.assertEqual(by_offset(profile), {1: "Pan", 2: "PanFine", 3: "Tilt", 4: "TiltFine", 5: "Dimmer", 6: "Red",
                                              7: "Zoom", 8: "Control1 Base"})
        self.assertEqual((meta["rdm_manufacturer_id"], meta["rdm_model_id"], meta["rdm_personality"]),
                         (0x0ABC, 0x11, 1))
        self.assertEqual(profile["model"], "Wash 12 Zoom")

    def test_unsafe_or_broken_files_are_refused(self):
        with self.assertRaises(ProfileFormatError):
            qxf_profiles('<!DOCTYPE x [<!ENTITY a "b">]><FixtureDefinition/>')
        with self.assertRaises(ProfileFormatError):
            gdtf_profiles(b"not a zip")
        with self.assertRaises(ProfileFormatError):
            ofl_profiles({"name": "x"})

    def test_read_any_file(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "par.qxf").write_text(QXF, encoding="utf-8")
            (folder / "wash.gdtf").write_bytes(gdtf_bytes())
            (folder / "testco").mkdir()
            (folder / "testco" / "spot.json").write_text(json.dumps(OFL), encoding="utf-8")
            (folder / "mine.json").write_text(json.dumps({"manufacturer": "Me", "model": "Box", "footprint": 2,
                                                           "channels": {"Dimmer": 1, "Red": 2}}), encoding="utf-8")
            for name, footprint in (("par.qxf", 7), ("wash.gdtf", 8), ("testco/spot.json", 10), ("mine.json", 2)):
                with self.subTest(name):
                    profiles, _skipped = read_profile_file(folder / name)
                    self.assertEqual(profiles[0]["profile"]["footprint"], footprint)
                    self.assertTrue(profiles[0]["meta"]["source"].startswith("Imported"))


class BundledLibraryTests(unittest.TestCase):
    def test_library_is_large_licensed_and_valid(self):
        entries = bundled_entries()
        self.assertGreater(len(entries), 5000)
        self.assertEqual({entry.license for entry in entries}, {"MIT", "Apache-2.0"})
        self.assertEqual({entry.origin for entry in entries}, {"library"})
        self.assertGreater(sum(entry.kind == "moving" for entry in entries), 1000)
        self.assertGreater(sum(entry.kind == "static" for entry in entries), 1000)
        folder = Path(__file__).with_name("reference_artwork") / "fixture_library"
        for name in ("LICENSES.md", "LICENSE-OpenFixtureLibrary.txt", "LICENSE-QLCplus-Apache-2.0.txt",
                     "SOURCES.json"):
            self.assertTrue((folder / name).is_file(), name)
        sources = json.loads((folder / "SOURCES.json").read_text(encoding="utf-8"))
        self.assertTrue(sources["open_fixture_library"]["commit"] and sources["qlcplus"]["commit"])
        for entry in entries[::250]:
            validate_profile(entry.profile)

    def test_it_is_read_one_fixture_at_a_time_and_says_the_same(self):
        # one step for the whole file kept Python's lock for 30 ms: a late DMX frame when Fixtures was opened while lights ran
        import fixture_catalog
        import gzip
        with gzip.open(fixture_catalog.LIBRARY_FILE, "rt", encoding="utf-8") as source:
            text = source.read()
        whole, longest = json.loads(text)["entries"], []
        real = json.loads
        with mock.patch.object(fixture_catalog.json, "loads", side_effect=lambda t, *a, **k: (longest.append(len(t)), real(t, *a, **k))[1]), \
                mock.patch.object(fixture_catalog.json, "load", side_effect=AssertionError("the whole file in one step")):
            self.assertEqual(fixture_catalog._library_items(text), whole)
        self.assertLess(max(longest), 1000)

    def test_a_damaged_library_is_empty_not_half(self):
        import fixture_catalog
        for text in ('{"entries": [{"a": 1}, ]}', '{"entries": [{"a": 1} {"b": 2}]}', '{"entries": [{"a": 1}', '{"entries": [{"a": 1}]', '{"entries": [{"a": 1}]} x', '{"version": 1}', '{"entries": [{"a": '):
            with self.subTest(text), self.assertRaises(ValueError):
                fixture_catalog._library_items(text)
        self.assertEqual(fixture_catalog._library_items('{"entries": []}'), [])
        self.assertEqual(fixture_catalog._library_items(' { "version":1, "entries" : [ {"a": [1]} , {"b": "]"} ] } '), [{"a": [1]}, {"b": "]"}])

    def test_each_function_appears_once_and_renamed_channels_are_never_driven(self):
        from fixture_formats import STANDARD
        for entry in bundled_entries():
            names = list(entry.profile["channels"])
            self.assertEqual(len({name.casefold() for name in names}), len(names))
            for name, offset in entry.profile["channels"].items():
                if name.endswith(f"(ch {offset})"):
                    self.assertNotIn(name, STANDARD)


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.entries, problems = load_catalog(self.folder.name)
        self.assertEqual(problems, [])

    def test_rdm_identity_ranks_first(self):
        glp = {"manufacturer": "GLP", "model": "impression Spot One", "footprint": 24, "manufacturer_id": 26476,
               "model_id": 0, "personality_index": 1}
        best = suggestion(self.entries, glp)
        self.assertEqual((best.entry.profile["model"], best.entry.mode), ("impression Spot One", "Normal 24-channel"))
        self.assertEqual(best.reasons[:3], ("RDM manufacturer", "RDM model", "personality"))

    def test_unknown_manufacturer_gets_no_suggestion(self):
        jiawei = {"manufacturer": "Jiawei", "model": "LED WASH", "footprint": 19, "manufacturer_id": 0x9B,
                  "model_id": 1, "personality_index": 1}
        self.assertIsNone(suggestion(self.entries, jiawei))
        self.assertTrue(all(match.entry.footprint == 19 for match in rank(self.entries, jiawei, limit=None)))

    def test_footprint_must_match(self):
        glp = {"manufacturer": "GLP", "model": "impression Spot One", "footprint": 25, "manufacturer_id": 26476,
               "model_id": 0, "personality_index": 1}
        self.assertTrue(all(match.entry.footprint == 25 for match in rank(self.entries, glp, limit=None)))

    def test_your_profile_is_applied_automatically_and_supersedes_older_ones(self):
        responder = {"uid": "009B:00000001", "manufacturer": "Jiawei", "model": "LED WASH", "footprint": 3,
                     "address": 1, "manufacturer_id": 0x9B, "model_id": 1, "personality_index": 1}
        first = profile_for_rdm({"manufacturer": "Jiawei", "model": "LED WASH", "footprint": 3,
                                 "channels": {"Dimmer": 1, "Red": 2, "Green": 3}}, responder)
        save_profile(first, self.folder.name)
        second = dict(first, model="LED WASH v2", channels={"Dimmer": 3, "Red": 1, "Green": 2})
        save_profile(second, self.folder.name)
        entries, _ = load_catalog(self.folder.name)
        yours = verified_profiles(entries)
        self.assertEqual([profile["model"] for profile in yours], ["LED WASH v2"])
        self.assertEqual(len(list(Path(self.folder.name, "superseded").glob("*.json"))), 1)
        from enterprise_pool import EnterprisePatch
        from rdm_import import review
        row = review(EnterprisePatch(), [responder], 8, yours)[0]
        self.assertTrue(row.ready)
        self.assertEqual(row.profile["channels"]["Dimmer"], 3)

    def test_search(self):
        found = search(self.entries, "glp impression", footprint=24)
        self.assertTrue(found and all("impression" in entry.profile["model"].casefold() for entry in found))


class EditorTests(unittest.TestCase):
    def test_collect_profile_requires_every_channel_and_a_reference(self):
        from profile_library import collect_profile
        with self.assertRaisesRegex(ValueError, "Missing: channel 2"):
            collect_profile("Jiawei", "LED WASH", "P1", "Manual", ["Dimmer", "", "Red"])
        with self.assertRaisesRegex(ValueError, "manual or chart"):
            collect_profile("Jiawei", "LED WASH", "P1", " ", ["Dimmer", "Red"])
        with self.assertRaisesRegex(ValueError, "repeats 'Red'"):
            collect_profile("Jiawei", "LED WASH", "P1", "Manual", ["Dimmer", "Red", "Red"])
        with self.assertRaisesRegex(ValueError, "named Dimmer"):
            collect_profile("Jiawei", "LED WASH", "P1", "Manual", ["Pan", "Tilt"])
        # Colours without a dimmer channel are enough: Pulse dims them.
        self.assertEqual(collect_profile("Jiawei", "PAR", "P1", "Manual", ["Red", "Green"])["channels"], {"Red": 1, "Green": 2, "Dimmer": 0})
        profile = collect_profile("Jiawei", "LED WASH", "Personality 1", "Manual p.7",
                                  ["Pan", "Tilt", "Dimmer", "No function", "No function", "Auto program"])
        self.assertEqual(by_offset(profile), {1: "Pan", 2: "Tilt", 3: "Dimmer", 4: "No function (ch 4)",
                                              5: "No function (ch 5)", 6: "Auto program"})
        self.assertEqual(profile["documentation"], "Manual p.7 · Personality 1")


if __name__ == "__main__":
    unittest.main()


class ProfileNeverOverwrittenSilentlyTests(unittest.TestCase):
    def test_a_changed_profile_of_the_same_name_keeps_the_previous_one(self):
        import tempfile
        from pathlib import Path
        from profile_library import save_profile
        base = {"manufacturer": "Acme", "model": "Wash 4", "footprint": 4,
                "channels": {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}}
        with tempfile.TemporaryDirectory() as folder:
            first = save_profile(dict(base), folder)
            replaced = []
            again = save_profile(dict(base), folder, replaced=replaced)       # identical: nothing kept
            self.assertEqual((again, replaced), (first, []))
            changed = dict(base, channels={"Dimmer": 1, "Red": 3, "Green": 4, "Blue": 2})
            save_profile(changed, folder, replaced=replaced)
            self.assertEqual(len(replaced), 1)
            kept = json.loads(Path(replaced[0]).read_text())
            self.assertEqual(kept["channels"]["Red"], 2)                       # the working mapping survives
            self.assertEqual(json.loads(first.read_text())["channels"]["Red"], 3)


class ShowMappingDifferenceTests(unittest.TestCase):
    def test_the_owners_corrected_rig_mapping_is_detected_against_the_library_profile(self):
        from types import SimpleNamespace
        from profile_library import show_mapping_differences
        library = {"footprint": 19, "channels": {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "MovementSpeed": 5,
                   "Zoom": 6, "Dimmer": 7, "Red": 8, "Green": 9, "Blue": 10, "White": 11, "Linear CTO": 12,
                   "Static Effect": 13, "Dynamic Effect": 14, "Effect Speed": 15, "Background R": 16,
                   "Background G": 17, "Background B": 18, "Reset Zoom / Reset": 19}}
        corrected = dict(library["channels"], Red=9, Green=10, Blue=11, White=12)
        corrected.pop("Linear CTO")
        corrected["Unassigned ch 8"] = 8
        patch = SimpleNamespace(fixtures={"MH25": SimpleNamespace(footprint=19, channels=corrected)})
        [(name, moved)] = show_mapping_differences(patch, library)
        self.assertEqual(name, "MH25")
        self.assertEqual(moved, {"Blue": (11, 10), "Green": (10, 9), "Red": (9, 8), "White": (12, 11)})
        patch.fixtures["MH25"].channels = dict(library["channels"])
        self.assertEqual(show_mapping_differences(patch, library), [])
