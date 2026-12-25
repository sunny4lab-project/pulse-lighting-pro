"""Lightkey project / profile import (NSKeyedArchiver property lists).

The archive here is synthetic: it follows the structure of a real Lightkey project
(LXFixtureProfile, LXPersonality, capability classes, LXDMXFixture, LXDMXUniverse) but
contains no operator data.
"""
import plistlib
import tempfile
import unittest
import uuid
from pathlib import Path

from fixture_catalog import entry_from_item, rank
from fixture_formats import ProfileFormatError, lightkey_profiles, read_profile_file


class Archive:
    def __init__(self):
        self.objects = ["$null"]
        self.classes = {}

    def add(self, value):
        self.objects.append(value)
        return plistlib.UID(len(self.objects) - 1)

    def cls(self, name):
        if name not in self.classes:
            self.classes[name] = self.add({"$classname": name, "$classes": [name, "NSObject"]})
        return self.classes[name]

    def obj(self, class_name, **fields):
        return self.add(dict(fields, **{"$class": self.cls(class_name)}))

    def array(self, items):
        return self.obj("NSArray", **{"NS.objects": list(items)})

    def dictionary(self, mapping):
        return self.obj("NSDictionary", **{"NS.keys": [self.add(k) for k in mapping],
                                           "NS.objects": [self.add(v) for v in mapping.values()]})

    def uuid(self, value):
        return self.obj("NSUUID", **{"NS.uuidbytes": value.bytes})

    def dmx_range(self, low, high):
        """Lightkey's C array of two bytes; 255 is written as -1."""
        return self.obj("_NSKeyedCoderOldStyleArray", **{"NS.count": 2, "NS.size": 1, "NS.type": 67,
                                                          "$0": low, "$1": high})

    def capability(self, class_name, channel, custom=None, ranges=((0, -1, None),), **params):
        settings = self.array([self.obj("LXSetting", params=self.dictionary(dict(params, **({"name": label}
                                                                                         if label else {}))),
                                        **{"$0": self.dmx_range(low, high)})
                               for low, high, label in ranges])
        return self.obj(class_name, channel=channel, settings=settings,
                        customName=self.add(custom) if custom else plistlib.UID(0))

    def dump(self, binary=True):
        def xml_form(value):                      # XML keyed archives use {"CF$UID": n}
            if isinstance(value, plistlib.UID):
                return {"CF$UID": value.data}
            if isinstance(value, dict):
                return {key: xml_form(entry) for key, entry in value.items()}
            if isinstance(value, list):
                return [xml_form(entry) for entry in value]
            return value
        top = {"root": plistlib.UID(1)}
        data = {"$version": 100000, "$archiver": "NSKeyedArchiver", "$top": top, "$objects": self.objects}
        if binary:
            return plistlib.dumps(data, fmt=plistlib.FMT_BINARY)
        return plistlib.dumps(xml_form(data), fmt=plistlib.FMT_XML)


def rig_archive():
    a = Archive()
    profile_id, universe_id = uuid.uuid4(), uuid.uuid4()
    layout = [("LXPanCapability", {}), ("LXPanFineCapability", {}), ("LXTiltCapability", {}),
              ("LXTiltFineCapability", {}), ("LXPanTiltSpeedCapability", {}), ("LXZoomCapability", {}),
              ("LXIntensityCapability", {}), ("LXColorComponentCapability", {"componentName": "Red"}),
              ("LXColorComponentCapability", {"componentName": "Green"}),
              ("LXColorComponentCapability", {"componentName": "Blue"}),
              ("LXColorComponentCapability", {"componentName": "CoolWhite"}),
              ("LXCustomCapability", {"continuous": True}, "Linear CTO"),
              ("LXCustomCapability", {"continuous": True}, "Static Effect"),
              ("LXCustomCapability", {"continuous": True}, "Dynamic Effect"),
              ("LXCustomCapability", {"continuous": True}, "Effect Speed"),
              ("LXCustomCapability", {"continuous": True}, "Background R"),
              ("LXCustomCapability", {"continuous": True}, "Background G"),
              ("LXCustomCapability", {"continuous": True}, "Background B"),
              ("LXCommandCapability", {}, None, ((0, -12, "Reset Zoom"), (-11, -1, "Reset")))]
    caps = []
    for channel, spec in enumerate(layout):
        name, params, *extra = spec
        custom = extra[0] if extra else None
        if custom == "Static Effect":
            extra = [custom, ((0, 127, None),)]
        caps.append(a.capability(name, channel, custom, *extra[1:2], **params))
    # Two capabilities on channel 0 of a second mode that disagree: no function.
    mixed = [a.capability("LXIntensityCapability", 0), a.capability("LXCustomCapability", 0, "Macro"),
             a.capability("LXIntensityCapability", 1)]
    no_dimmer = [a.capability("LXColorComponentCapability", 0, componentName="Red")]
    personalities = a.array([a.obj("LXPersonality", footprint=19, customName=plistlib.UID(0), capabilities=a.array(caps)),
                             a.obj("LXPersonality", footprint=2, customName=a.add("Two"), capabilities=a.array(mixed)),
                             a.obj("LXPersonality", footprint=1, customName=plistlib.UID(0),
                                   capabilities=a.array(no_dimmer))])
    a.obj("LXFixtureProfile", UUID=a.uuid(profile_id), manufacturer=a.add("TestMaker"), name=a.add("Wash 19"),
          personalities=personalities)
    a.obj("LXDMXUniverse", UUID=a.uuid(universe_id), index=2)
    for number, address in enumerate((1, 20, 39, 58, 77, 96, 115, 134), start=25):
        a.obj("LXDMXFixture", UUID=a.uuid(uuid.uuid4()), fixtureProfileUUID=a.uuid(profile_id),
              universeUUID=a.uuid(universe_id), personalityIndex=0, address=address - 1,
              shortName=a.add(f"MH{number}"))
    return a


class LightkeyTests(unittest.TestCase):
    def test_project_modes_channels_and_patch(self):
        profiles, skipped = lightkey_profiles(rig_archive().dump())
        self.assertEqual(skipped, [])                       # a mode without a dimmer channel gets a calculated one
        rig = next(item for item in profiles if item["profile"]["footprint"] == 19)
        channels = {offset: name for name, offset in rig["profile"]["channels"].items()}
        self.assertEqual(channels, {1: "Pan", 2: "PanFine", 3: "Tilt", 4: "TiltFine", 5: "MovementSpeed", 6: "Zoom",
                                    7: "Dimmer", 8: "Red", 9: "Green", 10: "Blue", 11: "White", 12: "Linear CTO",
                                    13: "Static Effect", 14: "Dynamic Effect", 15: "Effect Speed",
                                    16: "Background R", 17: "Background G", 18: "Background B",
                                    19: "Reset Zoom / Reset"})
        ranges = rig["profile"]["ranges"]
        self.assertEqual(ranges["7"], [[0, 255, "Intensity"]])
        self.assertEqual(ranges["13"], [[0, 127, "Static Effect"]])
        self.assertEqual(ranges["19"], [[0, 244, "Reset Zoom"], [245, 255, "Reset"]])
        self.assertEqual(len(ranges), 19)
        self.assertEqual([use["address"] for use in rig["meta"]["patched"]], [1, 20, 39, 58, 77, 96, 115, 134])
        self.assertEqual({use["universe"] for use in rig["meta"]["patched"]}, {2})
        self.assertIn("MH25 2.001", rig["profile"]["documentation"])
        self.assertEqual(rig["meta"]["kind"], "moving")

    def test_disagreeing_capabilities_on_one_channel_get_no_function(self):
        profiles, _ = lightkey_profiles(rig_archive().dump())
        two = next(item for item in profiles if item["profile"]["footprint"] == 2)
        self.assertEqual({offset: name for name, offset in two["profile"]["channels"].items()},
                         {1: "Intensity / Macro", 2: "Dimmer"})

    def test_read_profile_file_and_xml_plists(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, binary in (("show.lightkeyproj", True), ("fixture.lightkeyfxt", False)):
                path = Path(folder, name)
                path.write_bytes(rig_archive().dump(binary))
                profiles, _ = read_profile_file(path)
                self.assertEqual(sum(item["profile"]["footprint"] == 19 for item in profiles), 1, name)

    def test_empty_project_says_what_it_contains(self):
        """Structure of a real, empty Lightkey 5.7.4 project: one universe, no profiles."""
        a = Archive()
        a.obj("LXDMXUniverse", UUID=a.uuid(uuid.uuid4()), index=1, fixtures=a.array([]))
        top = a.obj("NSMutableDictionary", appVersion=a.add("5.7.4"))
        raw = plistlib.loads(a.dump())
        raw["$top"] = {"root": top} | {"appVersion": raw["$objects"][top.data]["appVersion"]}
        with self.assertRaisesRegex(ProfileFormatError, r"no fixture profiles \(Lightkey 5.7.4, 1 universe, "
                                                        r"0 patched fixtures\)"):
            lightkey_profiles(plistlib.dumps(raw, fmt=plistlib.FMT_BINARY))

    def test_not_a_lightkey_file(self):
        with self.assertRaises(ProfileFormatError):
            lightkey_profiles(plistlib.dumps({"hello": "world"}, fmt=plistlib.FMT_BINARY))
        with self.assertRaises(ProfileFormatError):
            lightkey_profiles(b"bplist00 not really")

    def test_patched_address_ranks_first(self):
        items, _ = lightkey_profiles(rig_archive().dump())
        entries = [entry_from_item(item, "file") for item in items]
        responder = {"footprint": 19, "address": 77, "manufacturer": "Jiawei", "model": "LED WASH",
                     "manufacturer_id": 0x9B, "model_id": 1, "personality_index": 1}
        best = rank(entries, responder, limit=1)[0]
        self.assertEqual(best.entry.profile["model"], "Wash 19")
        self.assertIn("patched at this address in your imported show", best.reasons)
        elsewhere = dict(responder, address=78)
        self.assertNotIn("patched at this address in your imported show", rank(entries, elsewhere, limit=1)[0].reasons)


if __name__ == "__main__":
    unittest.main()
