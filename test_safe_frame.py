"""Safe frame evidence: importers record defaults, inactive ranges and protected command channels;
the proposal prefills only documented values, never assumes zero, and Installation Output refuses
a review with an unconfirmed slot."""
import io
import plistlib
import unittest
import zipfile

from fixture_formats import gdtf_profiles, lightkey_profiles, ofl_profiles, qxf_profiles
from installation_output import Installation
from patch_engine import Fixture, Patch
from safe_frame import accept, check_review, propose, scripted_review, unresolved

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None


def fixture_from(profile, name="Head"):
    return Fixture(name, 1, 1, profile["footprint"], dict(profile["channels"]))


def by_slot(rows):
    return {row["channel"]: row for row in rows}


OFL = {
    "name": "Spot 6", "categories": ["Moving Head"],
    "availableChannels": {
        "Pan": {"fineChannelAliases": ["Pan fine"], "defaultValue": "50%", "capability": {"type": "Pan"}},
        "Dimmer": {"capability": {"type": "Intensity"}},
        "Shutter": {"capabilities": [
            {"dmxRange": [0, 7], "type": "ShutterStrobe", "shutterEffect": "Closed"},
            {"dmxRange": [8, 255], "type": "ShutterStrobe", "shutterEffect": "Open"}]},
        "Control": {"capabilities": [
            {"dmxRange": [0, 9], "type": "NoFunction"},
            {"dmxRange": [10, 19], "type": "Maintenance", "comment": "Lamp off"},
            {"dmxRange": [20, 255], "type": "Maintenance", "comment": "Reset"}]},
        "Effect speed": {"capability": {"type": "EffectSpeed", "speedStart": "slow", "speedEnd": "fast"}},
    },
    "modes": [{"name": "6ch", "channels": ["Pan", "Pan fine", "Dimmer", "Shutter", "Control", "Effect speed"]}],
}

QXF = """<?xml version="1.0" encoding="UTF-8"?>
<FixtureDefinition xmlns="http://www.qlcplus.org/FixtureDefinition">
 <Manufacturer>QCo</Manufacturer><Model>Par 4</Model><Type>Color Changer</Type>
 <Channel Name="Dimmer" Preset="IntensityMasterDimmer"/>
 <Channel Name="Red" Preset="IntensityRed"/>
 <Channel Name="Macro" Default="0"><Group Byte="0">Effect</Group>
  <Capability Min="0" Max="9">No function</Capability><Capability Min="10" Max="255">Macro 1</Capability></Channel>
 <Channel Name="Lamp"><Group Byte="0">Maintenance</Group>
  <Capability Min="0" Max="99">Lamp off</Capability><Capability Min="100" Max="255">Lamp on</Capability></Channel>
 <Mode Name="4ch"><Channel Number="0">Dimmer</Channel><Channel Number="1">Red</Channel>
  <Channel Number="2">Macro</Channel><Channel Number="3">Lamp</Channel></Mode>
</FixtureDefinition>"""

GDTF = """<?xml version="1.0" encoding="UTF-8"?>
<GDTF DataVersion="1.1"><FixtureType Name="Beam 4" LongName="Beam 4" Manufacturer="GCo">
 <DMXModes><DMXMode Name="Std" Geometry="Body"><DMXChannels>
  <DMXChannel DMXBreak="1" Offset="1" Geometry="Beam"><LogicalChannel Attribute="Dimmer">
   <ChannelFunction Attribute="Dimmer" DMXFrom="0/1" Default="0/1"/></LogicalChannel></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="2,3" Geometry="Yoke"><LogicalChannel Attribute="Tilt">
   <ChannelFunction Attribute="Tilt" DMXFrom="0/2" Default="32768/2"/></LogicalChannel></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="4" Geometry="Head"><LogicalChannel Attribute="Shutter1">
   <ChannelFunction Name="Shutter" Attribute="Shutter1" DMXFrom="0/1">
    <ChannelSet Name="Closed" DMXFrom="0/1"/><ChannelSet Name="Open" DMXFrom="32/1"/></ChannelFunction>
  </LogicalChannel></DMXChannel>
  <DMXChannel DMXBreak="1" Offset="5" Geometry="Body"><LogicalChannel Attribute="Control1">
   <ChannelFunction Name="Ctrl" Attribute="Control1" DMXFrom="0/1">
    <ChannelSet Name="Idle" DMXFrom="0/1"/><ChannelSet Name="Reset" DMXFrom="200/1"/></ChannelFunction>
  </LogicalChannel></DMXChannel>
 </DMXChannels></DMXMode></DMXModes></FixtureType></GDTF>"""


def gdtf_bytes(text=GDTF):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("description.xml", text)
    return buffer.getvalue()


class ImporterEvidenceTests(unittest.TestCase):
    def test_ofl_defaults_inactive_ranges_and_maintenance(self):
        (built,), _ = ofl_profiles(OFL, source="OFL test")
        profile = built["profile"]
        self.assertEqual(profile["defaults"], {"1": 128, "2": 0})            # 50 % of 16 bits = 32768
        self.assertEqual(profile["protected"], [5])
        self.assertIn([0, 7, "Shutter Closed"], profile["ranges"]["4"])
        rows = by_slot(propose(fixture_from(profile), profile, "OFL test"))
        self.assertEqual((rows["Dimmer"]["value"], rows["Dimmer"]["status"]), (0, "rule"))
        self.assertEqual((rows["Shutter"]["value"], rows["Shutter"]["status"]), (0, "documented"))
        self.assertEqual((rows["Pan"]["value"], rows["Pan"]["status"]), (128, "unverified"))   # moves on arm
        self.assertEqual((rows["Control"]["value"], rows["Control"]["status"]), (0, "documented"))
        self.assertEqual(rows["Effect speed"]["status"], "missing")
        self.assertIsNone(rows["Effect speed"]["value"])                     # never assumed to be 0

    def test_qlc_default_and_lamp_command_is_never_a_safe_value(self):
        (built,), _ = qxf_profiles(QXF)
        profile = built["profile"]
        self.assertEqual(profile["defaults"], {"3": 0})
        self.assertEqual(profile["protected"], [4])
        rows = by_slot(propose(fixture_from(profile), profile))
        self.assertEqual(rows["Macro"]["status"], "documented")
        self.assertEqual(rows["Lamp"]["status"], "missing")                  # "Lamp off" is a command
        self.assertIn("protected command channel", rows["Lamp"]["evidence"])
        self.assertEqual((rows["Red"]["value"], rows["Red"]["status"]), (0, "unverified"))

    def test_gdtf_defaults_channel_sets_and_control_attribute(self):
        (built,), _ = gdtf_profiles(gdtf_bytes())
        profile = built["profile"]
        self.assertEqual(profile["defaults"], {"1": 0, "2": 128, "3": 0})
        self.assertEqual(profile["protected"], [5])
        self.assertIn([0, 31, "Closed"], profile["ranges"]["4"])
        rows = propose(fixture_from(profile), profile)
        self.assertEqual([row["value"] for row in rows], [0, 128, 0, 0, 0])
        self.assertEqual([row["status"] for row in rows], ["rule", "unverified", "unverified", "documented",
                                                           "documented"])

    def test_lightkey_command_channels_are_protected_and_named_settings_are_evidence(self):
        from test_lightkey_import import Archive
        a = Archive()
        caps = [a.capability("LXIntensityCapability", 0),
                a.capability("LXShutterStrobeCapability", 1, None, ((0, 9, "Closed"), (10, -1, "Open"))),
                a.capability("LXCommandCapability", 2, None, ((0, 9, "No function"), (10, -1, "Reset"))),
                a.capability("LXCommandCapability", 3, None, ((0, 99, "Lamp off"), (100, -1, "Lamp on"))),
                a.capability("LXCustomCapability", 4, "Effect speed")]
        a.obj("LXFixtureProfile", manufacturer=a.add("KCo"), name=a.add("Spot 5"), personalities=a.array([
            a.obj("LXPersonality", footprint=5, customName=plistlib.UID(0), capabilities=a.array(caps))]))
        (built,), _ = lightkey_profiles(a.dump())
        profile = built["profile"]
        self.assertEqual(profile["protected"], [3, 4])
        self.assertNotIn("defaults", profile)                  # none declared: none invented
        rows = propose(fixture_from(profile), profile)
        self.assertEqual([row["status"] for row in rows], ["rule", "documented", "documented", "missing", "missing"])
        self.assertEqual([row["value"] for row in rows][:3], [0, 0, 0])


    def test_lightkey_590_layout_ring_colours_gap_and_stop(self):
        """Structure seen in a Lightkey 5.9.3 wash profile (synthetic values): a command channel that
        documents only its commands, a second RGB ring, rotation 'Stop' and program 'Off' ranges."""
        from test_lightkey_import import Archive
        a = Archive()
        caps = [a.capability("LXIntensityCapability", 0),
                a.capability("LXColorComponentCapability", 1, componentName="Red"),
                a.capability("LXColorComponentCapability", 2, componentName="Red"),        # LED ring
                a.capability("LXCommandCapability", 3, None, ((11, 16, "Dimmer Smooth"), (231, 245, "Reset All"))),
                a.capability("LXCustomCapability", 4, "Lens Rotation",
                             ((0, 127, "Index"), (128, 190, "CW Rotation"), (191, 192, "Stop"))),
                a.capability("LXCustomCapability", 5, "Built-in Program", ((0, 5, "Off"), (6, 20, "Program 1"))),
                a.capability("LXZoomCapability", 6)]
        a.obj("LXFixtureProfile", manufacturer=a.add("WCo"), name=a.add("Wash 7"), personalities=a.array([
            a.obj("LXPersonality", footprint=7, customName=plistlib.UID(0), capabilities=a.array(caps))]))
        (built,), _ = lightkey_profiles(a.dump())
        profile = built["profile"]
        self.assertEqual(profile["intensity"], [1, 2, 3])
        rows = propose(fixture_from(profile), profile)
        self.assertEqual([(row["value"], row["status"]) for row in rows],
                         [(0, "rule"), (0, "unverified"), (0, "unverified"), (0, "unverified"),
                          (191, "documented"), (0, "documented"), (None, "missing")])
        self.assertIn("0–10 carry no documented command", rows[3]["evidence"])


    def test_lightkey_573_codes_lamp_gobo_open_and_white_components(self):
        """Structures seen in a Lightkey 5.7.3 rig (synthetic values): warm/cool white and fine
        components, a lamp capability, an open gobo slot, an effect named 'White Wave' and an
        auto-run channel whose first range is a bare 'Off'."""
        from test_lightkey_import import Archive
        a = Archive()
        caps = [a.capability("LXIntensityCapability", 0),
                a.capability("LXColorComponentCapability", 1, componentName="WarmWhite"),
                a.capability("LXColorComponentCapability", 2, componentName="CoolWhiteFine"),
                a.capability("LXLampCapability", 3, None, ((100, 105, None), (200, 205, None))),
                a.capability("LXGoboCapability", 4, None, ((0, 4, None), (5, 9, None))),
                a.capability("LXCustomCapability", 5, "Effect", ((0, 233, "Colour Chase"), (234, -1, "White Wave"))),
                a.capability("LXCommandCapability", 6, None, ((0, 0, "Off"), (1, 99, "Auto Run"), (200, -1, "Reset"))),
                a.capability("LXShutterStrobeCapability", 7, None, ((0, 3, None), (4, -1, None)))]
        a.obj("LXFixtureProfile", manufacturer=a.add("BCo"), name=a.add("Spot 8"), personalities=a.array([
            a.obj("LXPersonality", footprint=8, customName=plistlib.UID(0), capabilities=a.array(caps))]))
        archive = plistlib.loads(a.dump())
        objects = archive["$objects"]
        self.lightkey_patch_params(objects)
        (built,), _ = lightkey_profiles(plistlib.dumps(archive, fmt=plistlib.FMT_BINARY))
        profile = built["profile"]
        self.assertEqual(profile["intensity"], [1, 2, 3])
        self.assertEqual(profile["protected"], [4, 7])
        rows = propose(fixture_from(profile), profile)
        self.assertEqual([(row["value"], row["status"]) for row in rows],
                         [(0, "rule"), (0, "unverified"), (0, "unverified"), (0, "unverified"),
                          (0, "documented"), (None, "missing"), (0, "unverified"), (None, "missing")])
        self.assertIn("0–99 carry no documented command", rows[3]["evidence"])     # never "Lamp off"
        self.assertIn("Open (no gobo)", rows[4]["evidence"])
        self.assertEqual([label for *_r, label in profile["ranges"]["8"]], ["Shutter open", "ShutterStrobe (Lightkey mode 2)"])

    @staticmethod
    def lightkey_patch_params(objects):
        """Give the synthetic lamp, gobo and shutter settings the parameters Lightkey writes."""
        def uid(value):
            objects.append(value)
            return plistlib.UID(len(objects) - 1)
        classes = {i: o.get("$classname") for i, o in enumerate(objects) if isinstance(o, dict) and "$classname" in o}
        for capability in objects:
            if not isinstance(capability, dict) or not isinstance(capability.get("$class"), plistlib.UID):
                continue
            name = classes.get(capability["$class"].data)
            if name not in ("LXLampCapability", "LXGoboCapability", "LXShutterStrobeCapability"):
                continue
            settings = objects[capability["settings"].data]["NS.objects"]
            for index, setting in enumerate(settings):
                params = objects[objects[setting.data]["params"].data]
                if name == "LXLampCapability":
                    key, value = "on", index == 1
                elif name == "LXGoboCapability":
                    key, value = "goboIdentifier", "builtin.open" if index == 0 else "numeric.1"
                else:
                    key, value = "mode", index + 1
                params["NS.keys"] = [uid(key)]
                params["NS.objects"] = [uid(value)]


class ReviewTests(unittest.TestCase):
    def setUp(self):
        (built,), _ = ofl_profiles(OFL)
        self.profile = built["profile"]
        self.fixture = fixture_from(self.profile)

    def test_without_a_profile_only_intensity_is_prefilled(self):
        rows = propose(self.fixture)
        self.assertEqual([row["status"] for row in rows].count("missing"), 5)
        self.assertEqual(len(unresolved(rows)), 5)
        with self.assertRaisesRegex(ValueError, "Enter or confirm"):
            accept(rows)

    def test_profile_with_other_channels_is_not_used(self):
        other = dict(self.profile, channels={"Dimmer": 1})
        self.assertEqual(sum(row["status"] == "missing" for row in propose(self.fixture, other)), 5)

    def test_installation_refuses_an_unconfirmed_slot(self):
        patch = Patch()
        patch.add(self.fixture)
        slots, review = scripted_review([128, 0, 0, 0, 0, 12])(None, self.fixture, self.profile)
        self.assertEqual(slots, [128, 0, 0, 0, 0, 12])
        config = {"fixtures": [{"entry": {"name": "Head", "universe": 1, "address": 1, "group": "All",
                                          "profile": {"manufacturer": "TestCo", "model": "Spot 6", "footprint": 6,
                                                      "channels": dict(self.fixture.channels)},
                                          "safe_slots": slots, "movement_limits": {"Pan": [0, 65535]},
                                          "channel_limits": {"Shutter": [0, 255]}},
                                "chart": "Manual 6ch", "ranges": {"Dimmer": [0, 255]}, "safe_review": review}],
                  "routes": {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}}
        Installation(patch, config)
        review[5] = dict(review[5], status="missing")
        with self.assertRaisesRegex(ValueError, "unconfirmed safe value"):
            Installation(patch, config)
        review[5] = dict(review[5], status="confirmed", value=13)
        with self.assertRaisesRegex(ValueError, "differs"):
            check_review(review, slots, "Head")

    def test_rdm_record_without_evidence_borrows_it_from_the_saved_profile_of_the_same_model(self):
        from types import SimpleNamespace
        from safe_frame import profile_for
        bare = {k: v for k, v in self.profile.items() if k not in ("ranges", "defaults", "protected", "intensity")}
        records = {"Head": {"profile": bare}}
        saved = SimpleNamespace(origin="yours", profile=self.profile)
        other = SimpleNamespace(origin="yours", profile=dict(self.profile, model="Other head"))
        merged, source = profile_for(self.fixture, records, [saved, other])
        self.assertEqual(merged["defaults"], self.profile["defaults"])
        self.assertIn("evidence from your saved profile", source)
        alone, _ = profile_for(self.fixture, records, [other])        # different model: nothing borrowed
        self.assertNotIn("defaults", alone)

    def test_scripted_operator_cannot_contradict_documented_values(self):
        with self.assertRaisesRegex(ValueError, "documented"):
            scripted_review([128, 0, 0, 200, 0, 12])(None, self.fixture, self.profile)


@unittest.skipIf(tk is None, "Tk not available")
class DialogTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            self.skipTest(f"No display: {exc}")
        self.root.withdraw()
        (built,), _ = ofl_profiles(OFL)
        self.profile = built["profile"]

    def tearDown(self):
        from safe_frame import review_dialog
        review_dialog.on_open = None
        self.root.destroy()

    def test_dialog_requires_values_and_confirmation(self):
        from safe_frame import review_dialog
        seen = {}

        def operate(dialog):
            seen["done_before"] = str(dialog.done.cget("state"))
            dialog.tree.selection_set(["6"])                 # Effect speed: missing
            dialog.value.set("300")
            dialog.set_value()
            seen["range_message"] = dialog.message.cget("text")
            dialog.value.set("12")
            dialog.set_value()
            dialog.tree.selection_set(["3"])                 # intensity stays 0
            dialog.value.set("40")
            dialog.set_value()
            seen["rule_message"] = dialog.message.cget("text")
            dialog.tree.selection_set(["1", "2"])            # pan / pan fine prefilled: confirm
            dialog.confirm()
            seen["done_after"] = str(dialog.done.cget("state"))
            dialog.finish()

        review_dialog.on_open = operate
        slots, review = review_dialog(self.root, fixture_from(self.profile), self.profile, "OFL")
        self.assertEqual(seen["done_before"], "disabled")
        self.assertIn("0 to 255", seen["range_message"])
        self.assertIn("requires 0", seen["rule_message"])
        self.assertEqual(seen["done_after"], "normal")
        self.assertEqual(slots, [128, 0, 0, 0, 0, 12])
        self.assertEqual([row["status"] for row in review],
                         ["confirmed", "confirmed", "rule", "documented", "documented", "confirmed"])

    def test_closing_the_dialog_cancels(self):
        from installation_configuration import ConfigurationCancelled
        from safe_frame import review_dialog
        review_dialog.on_open = lambda dialog: dialog.destroy()
        with self.assertRaises(ConfigurationCancelled):
            review_dialog(self.root, fixture_from(self.profile), self.profile)


if __name__ == "__main__":
    unittest.main()
