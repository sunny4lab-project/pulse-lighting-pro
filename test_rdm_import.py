"""RDM fixture import: profile matching, conflicts, universe assignment and the mapping gate.

Responders are modelled on the physical discovery of 2026-12-08 (eight Jiawei LED WASH,
19 channels, personality 1 of 2). Four UIDs are the ones recorded in
HARDWARE_VERIFICATION.md; the other four are synthetic stand-ins, because their UIDs
were not captured. These tests are simulated, not physical evidence.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

from enterprise_pool import EnterprisePatch
from installation_output import Installation
from patch_engine import Fixture
from profile_library import load_profiles, profile_for_rdm, save_profile
from rdm_import import (READY, apply_import, confirm_mapping, decode_records, mapping_problems, mapping_state,
                        plan_import, rdm_records, review, revoke_mapping)
from show_project import load_show, save_show

RECORDED = {1: "009B:D8BC419F", 20: "009B:B43C2796", 58: "009B:B69C457B", 96: "009B:E1547966"}
JIAWEI_MODEL = 0x0102          # stand-in: the real model ID was not recorded


def responder(address, uid=None, **changes):
    uid = uid or RECORDED.get(address) or f"009B:0000{address:04X}"
    value = int(uid.replace(":", ""), 16)
    entry = {"uid": uid, "manufacturer": "Jiawei", "model": "LED WASH", "address": address, "footprint": 19,
             "personality": "1/2", "software": "13.00.00", "uid_value": value, "manufacturer_id": value >> 32,
             "model_id": JIAWEI_MODEL, "personality_index": 1, "personality_count": 2}
    entry.update(changes)
    return entry


RIG = [responder(address) for address in (1, 20, 39, 58, 77, 96, 115, 134)]

# A plausible 19-channel wash layout for tests only; the real chart comes from the manual.
WASH = {"manufacturer": "Jiawei", "model": "LED WASH", "footprint": 19,
        "documentation": "Test layout, not the manufacturer's chart",
        "channels": {"Dimmer": 1, "Strobe": 2, "Red": 3, "Green": 4, "Blue": 5, "White": 6,
                     **{f"Aux {n}": 6 + n for n in range(1, 14)}}}


def bound():
    return profile_for_rdm(WASH, RIG[0])


class MatchingTests(unittest.TestCase):
    def test_without_a_profile_every_fixture_needs_one(self):
        rows = review(EnterprisePatch(), RIG, 8, [])
        self.assertEqual({row.status for row in rows}, {"Needs a verified profile"})

    def test_profile_bound_to_rdm_identity_matches_automatically(self):
        rows = review(EnterprisePatch(), RIG, 8, [bound()])
        self.assertTrue(all(row.ready for row in rows))
        self.assertEqual({row.match for row in rows}, {"RDM identity"})

    def test_plain_profile_without_rdm_identity_is_not_matched_automatically(self):
        rows = review(EnterprisePatch(), RIG, 8, [WASH])
        self.assertFalse(any(row.ready for row in rows))

    def test_other_personality_or_footprint_does_not_match(self):
        other = [responder(1, personality_index=2), responder(20, footprint=7)]
        rows = review(EnterprisePatch(), other, 8, [bound()])
        self.assertEqual(rows[0].status, "Needs a verified profile")
        self.assertEqual(rows[1].status, "Needs a verified profile")

    def test_two_different_matching_profiles_ask_the_operator(self):
        variant = dict(bound(), channels=dict(WASH["channels"], Dimmer=19, **{"Aux 13": 1}))
        rows = review(EnterprisePatch(), RIG[:1], 8, [bound(), variant])
        self.assertIn("Several verified profiles", rows[0].status)
        chosen = review(EnterprisePatch(), RIG[:1], 8, [bound(), variant], {rows[0].rdm_key(): variant})
        self.assertTrue(chosen[0].ready)
        self.assertEqual(chosen[0].match, "Chosen by operator")

    def test_identical_profiles_from_two_files_count_once(self):
        rows = review(EnterprisePatch(), RIG[:1], 8, [bound(), dict(bound())])
        self.assertTrue(rows[0].ready)

    def test_wrong_footprint_choice_is_blocked(self):
        short = dict(WASH, footprint=7, channels={"Dimmer": 1, "Red": 2})
        rows = review(EnterprisePatch(), RIG[:1], 8, [], {(0x009B, JIAWEI_MODEL, 1): short})
        self.assertIn("Profile has 7 channels", rows[0].status)

    def test_preview_only_profile_is_refused(self):
        preview = dict(bound(), preview_only=True)
        rows = review(EnterprisePatch(), RIG[:1], 8, [], {(0x009B, JIAWEI_MODEL, 1): preview})
        self.assertIn("Preview-only", rows[0].status)
        with self.assertRaises(ValueError):
            profile_for_rdm(dict(WASH, preview_only=True), RIG[0])


class ConflictTests(unittest.TestCase):
    def test_overlap_with_existing_patch_fixture(self):
        patch = EnterprisePatch()
        patch.add(Fixture("House par", 8, 30, 6, {"Dimmer": 1}))
        rows = {row.address: row for row in review(patch, RIG, 8, [bound()])}
        self.assertIn("Overlaps House par (slots 30–35)", rows[20].status)
        self.assertTrue(rows[1].ready and rows[39].ready)

    def test_same_addresses_on_another_universe_do_not_conflict(self):
        patch = EnterprisePatch()
        patch.add(Fixture("House par", 1, 30, 6, {"Dimmer": 1}))
        self.assertTrue(all(row.ready for row in review(patch, RIG, 8, [bound()])))

    def test_overlap_between_discovered_fixtures(self):
        rows = {row.address: row for row in review(EnterprisePatch(), RIG + [responder(10)], 8, [bound()])}
        self.assertTrue(rows[1].status.startswith("Overlaps RDM fixture"))
        self.assertTrue(rows[10].status.startswith("Overlaps RDM fixture"))
        self.assertTrue(rows[20].status.startswith("Overlaps RDM fixture"))
        self.assertTrue(rows[39].ready)

    def test_unaddressed_and_silent_fixtures(self):
        rows = review(EnterprisePatch(), [responder(0, uid="009B:00000001"),
                                         responder(500, uid="009B:00000002"),
                                         {"uid": "009B:00000003", "model": "No device info"}], 8, [bound()])
        self.assertEqual(rows[0].status, "DMX address unassigned or outside the universe")
        self.assertEqual(rows[1].status, "DMX address unassigned or outside the universe")
        self.assertEqual(rows[2].status, "No device information from this fixture")

    def test_unaddressed_fixture_does_not_conflict_with_slot_one(self):
        rows = review(EnterprisePatch(), [responder(1), responder(0, uid="009B:0000ABCD")], 8, [WASH and bound()])
        self.assertTrue(rows[0].ready)

    def test_universe_is_validated(self):
        for universe in (0, 64000, "8"):
            with self.assertRaises(ValueError):
                review(EnterprisePatch(), RIG, universe, [])


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.patch = EnterprisePatch()
        self.rows = review(self.patch, RIG, 8, [bound()])

    def test_bulk_import_at_discovered_addresses_on_the_chosen_universe(self):
        planned = plan_import(self.patch, self.rows, [row.uid for row in self.rows], 8, "Wash")
        names = apply_import(self.patch, planned)
        self.assertEqual(names, [f"LED WASH {n}" for n in range(1, 9)])
        self.assertEqual([self.patch.fixtures[n].address for n in names], [1, 20, 39, 58, 77, 96, 115, 134])
        self.assertEqual({self.patch.fixtures[n].universe for n in names}, {8})
        self.assertEqual({self.patch.fixtures[n].group for n in names}, {"Wash"})
        self.assertTrue(self.patch.blackout)
        self.assertFalse(self.patch.simulation_only)
        self.assertEqual(rdm_records(self.patch)["LED WASH 1"]["uid"], "009B:D8BC419F")
        self.assertEqual(len(mapping_problems(self.patch)), 8)

    def test_partial_selection_and_numbering_continue(self):
        apply_import(self.patch, plan_import(self.patch, self.rows, [RECORDED[1], RECORDED[20]], 8, "Wash"))
        rows = review(self.patch, RIG, 8, [bound()])
        self.assertEqual(sum(row.ready for row in rows), 6)
        self.assertTrue(any(row.status == "Already patched as LED WASH 1" for row in rows))
        names = apply_import(self.patch, plan_import(self.patch, rows, [r.uid for r in rows if r.ready], 8, "Wash"))
        self.assertEqual(names[0], "LED WASH 3")

    def test_blocked_selection_changes_nothing(self):
        rows = review(self.patch, RIG, 8, [])
        with self.assertRaisesRegex(ValueError, "Needs a verified profile"):
            plan_import(self.patch, rows, [rows[0].uid], 8, "Wash")
        self.assertEqual(self.patch.fixtures, {})

    def test_simulation_only_show_is_refused(self):
        self.patch.add(Fixture("Virtual", 1, 1, 4, {"Dimmer": 1}))
        self.patch.simulation_only = True
        with self.assertRaisesRegex(ValueError, "simulation-only"):
            plan_import(self.patch, self.rows, [self.rows[0].uid], 8, "Wash")

    def test_group_and_selection_are_validated(self):
        with self.assertRaises(ValueError):
            plan_import(self.patch, self.rows, [], 8, "Wash")
        with self.assertRaises(ValueError):
            plan_import(self.patch, self.rows, ["not-a-uid"], 8, "Wash")
        with self.assertRaises(ValueError):
            plan_import(self.patch, self.rows, [self.rows[0].uid], 8, " ")


class MappingGateTests(unittest.TestCase):
    def setUp(self):
        self.patch = EnterprisePatch()
        rows = review(self.patch, RIG, 8, [bound()])
        self.names = apply_import(self.patch, plan_import(self.patch, rows, [r.uid for r in rows], 8, "Wash"))

    def test_installation_refuses_unconfirmed_mapping(self):
        with self.assertRaisesRegex(ValueError, "Confirm the channel mapping"):
            Installation(self.patch, {"fixtures": [], "routes": {}})

    def test_configuration_refuses_unconfirmed_mapping(self):
        try:
            from installation_configuration import configure_installation
        except ImportError:
            self.skipTest("Tk not available")
        with self.assertRaisesRegex(ValueError, "Confirm the channel mapping"):
            configure_installation(None, self.patch)

    def test_confirmation_clears_the_gate_until_the_patch_changes(self):
        confirm_mapping(self.patch, self.names, "admin", "2026-12-08T20:40:00-0600")
        self.assertEqual(mapping_problems(self.patch), [])
        with self.assertRaisesRegex(ValueError, "Each reviewed fixture|Review every"):
            Installation(self.patch, {"fixtures": [], "routes": {}})   # gets past the mapping gate
        moved = self.patch.fixtures["LED WASH 8"]
        self.patch.fixtures["LED WASH 8"] = Fixture(moved.name, moved.universe, 200, moved.footprint,
                                                    moved.channels, moved.group)
        self.assertEqual(mapping_state(self.patch, "LED WASH 8"), "changed")
        self.assertEqual(mapping_problems(self.patch),
                         ["LED WASH 8: patch changed since its channel mapping was confirmed"])

    def test_confirmation_needs_an_operator_and_known_fixtures(self):
        with self.assertRaises(ValueError):
            confirm_mapping(self.patch, self.names, "", "now")
        with self.assertRaises(ValueError):
            confirm_mapping(self.patch, ["House par"], "admin", "now")

    def test_revoke_and_removal(self):
        confirm_mapping(self.patch, self.names, "admin", "now")
        revoke_mapping(self.patch, ["LED WASH 2"])
        self.assertEqual(mapping_problems(self.patch), ["LED WASH 2: channel mapping not confirmed"])
        self.patch.remove(["LED WASH 2"])
        self.assertEqual(mapping_problems(self.patch), [])

    def test_manually_patched_fixtures_are_not_affected(self):
        patch = EnterprisePatch()
        patch.add(Fixture("Par", 1, 1, 4, {"Dimmer": 1}))
        self.assertEqual(mapping_problems(patch), [])


class SharedReviewTests(unittest.TestCase):
    """Installation Output review: one review can cover fixtures with an identical layout."""

    def setUp(self):
        try:
            import installation_configuration  # noqa: F401
        except ImportError:
            self.skipTest("Tk not available")
        self.patch = EnterprisePatch()
        rows = review(self.patch, RIG, 8, [bound()])
        names = apply_import(self.patch, plan_import(self.patch, rows, [r.uid for r in rows], 8, "Wash"))
        confirm_mapping(self.patch, names, "admin", "now")
        self.patch.add(Fixture("House par", 8, 200, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}))

    def run_review(self, share):
        from unittest import mock
        from installation_configuration import configure_installation
        asked = []

        def answer(title, prompt, initialvalue="", parent=None):
            asked.append((title, initialvalue))
            if title in ("Fixture manufacturer", "Fixture model", "Reviewed channel chart"):
                return initialvalue or "Documented"
            if title == "Physical attributes":
                return "Dimmer,Red"
            return "0,255"

        routes = SimpleRoutes({"8": {"protocol": "Art-Net", "host": "127.0.0.1"}})
        from safe_frame import scripted_review
        with mock.patch("installation_configuration.simpledialog.askstring", side_effect=answer), \
                mock.patch("installation_configuration.review_safe_frame",
                           scripted_review(lambda fixture: [0] * fixture.footprint, asked)), \
                mock.patch("installation_configuration.messagebox.askyesno", return_value=share):
            config = configure_installation(None, self.patch, routes)
        return config, asked

    def test_one_review_covers_identical_fixtures(self):
        config, asked = self.run_review(True)
        self.assertEqual(len(config["fixtures"]), 9)
        self.assertEqual(sum(title == "Fixture safe frame" for title, _ in asked), 2)   # one wash, one par
        Installation(self.patch, config)                       # accepted as a complete review
        first = [e for e in config["fixtures"] if e["entry"]["name"] == "LED WASH 1"][0]
        self.assertEqual(first["entry"]["profile"]["manufacturer"], "Jiawei")         # prefilled from RDM
        self.assertIn(("Fixture model", "LED WASH"), asked)

    def test_declining_reviews_each_fixture(self):
        config, asked = self.run_review(False)
        self.assertEqual(sum(title == "Fixture safe frame" for title, _ in asked), 9)


class SimpleRoutes:
    def __init__(self, routes):
        self._routes = routes

    def routes(self):
        return dict(self._routes), {}


class RemapTests(unittest.TestCase):
    def setUp(self):
        from rdm_import import apply_import, plan_import, review
        self.patch = EnterprisePatch()
        profile = dict(profile_for_rdm(WASH, RIG[0]), ranges={"19": [[0, 9, "No function"], [10, 255, "Reset"]]})
        rows = review(self.patch, RIG, 8, [profile])
        apply_import(self.patch, plan_import(self.patch, rows, [r.uid for r in rows], 8, "Wash"))

    def test_correction_keeps_addresses_and_resets_confirmation(self):
        from rdm_import import confirm_mapping, identical_fixtures, remap_fixtures
        names = list(self.patch.fixtures)
        self.assertEqual(rdm_records(self.patch)[names[0]]["ranges"]["19"][1], [10, 255, "Reset"])
        confirm_mapping(self.patch, names, "sunny", "now")
        before = {n: (f.universe, f.address, f.group) for n, f in self.patch.fixtures.items()}
        self.assertEqual(identical_fixtures(self.patch, names[0]), names)
        corrected = dict(WASH, channels={**{k: v for k, v in WASH["channels"].items()}})
        swap = {v: k for k, v in corrected["channels"].items()}
        corrected["channels"][swap[8]], corrected["channels"][swap[9]] = 9, 8
        self.patch.blackout = False
        remap_fixtures(self.patch, names, corrected)
        self.assertEqual({n: (f.universe, f.address, f.group) for n, f in self.patch.fixtures.items()}, before)
        self.assertTrue(all(f.channels == corrected["channels"] for f in self.patch.fixtures.values()))
        self.assertTrue(self.patch.blackout)
        self.assertEqual(len(mapping_problems(self.patch)), 8)
        self.assertNotIn("ranges", rdm_records(self.patch)[names[0]])

    def test_correction_must_keep_the_footprint(self):
        from rdm_import import remap_fixtures
        with self.assertRaises(ValueError):
            remap_fixtures(self.patch, list(self.patch.fixtures), dict(WASH, footprint=20))

    def test_ranges_survive_the_show_file(self):
        from rdm_import import decode_records, encode_records
        decoded = decode_records(json.loads(json.dumps(encode_records(self.patch))), self.patch)
        self.assertEqual(next(iter(decoded.values()))["ranges"]["19"], [[0, 9, "No function"], [10, 255, "Reset"]])
        bad = encode_records(self.patch)
        bad[0]["ranges"] = {"19": [[10, 5, "Reset"]]}
        with self.assertRaises(ValueError):
            decode_records(bad, self.patch)


class ShowFileTests(unittest.TestCase):
    def test_records_and_confirmation_survive_save_and_load(self):
        patch = EnterprisePatch()
        rows = review(patch, RIG, 8, [bound()])
        names = apply_import(patch, plan_import(patch, rows, [r.uid for r in rows], 8, "Wash"))
        confirm_mapping(patch, names[:3], "admin", "2026-12-08T20:40:00-0600")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "rig.json")
            save_show(path, patch, {})
            loaded, _cues = load_show(path)
        self.assertEqual(rdm_records(loaded), rdm_records(patch))
        self.assertEqual(len(mapping_problems(loaded)), 5)

    def test_shows_without_records_load_unchanged(self):
        patch = EnterprisePatch()
        patch.add(Fixture("Par", 1, 1, 4, {"Dimmer": 1}))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "plain.json")
            save_show(path, patch, {})
            self.assertNotIn("rdm_fixtures", json.loads(Path(path).read_text()))
            loaded, _cues = load_show(path)
        self.assertEqual(rdm_records(loaded), {})

    def test_malformed_records_are_rejected(self):
        patch = EnterprisePatch()
        patch.add(Fixture("Par", 1, 1, 4, {"Dimmer": 1}))
        good = {"name": "Par", "uid": "009B:00000001", "manufacturer_id": 155, "model_id": 1, "personality": 1}
        self.assertEqual(decode_records([good], patch)["Par"]["confirmed"], None)
        for bad in ([dict(good, name="Missing")], [good, good], [dict(good, model_id=-1)],
                    [dict(good, confirmed={"by": "x"})], {"Par": good}):
            with self.assertRaises(ValueError):
                decode_records(bad, patch)


class ProfileLibraryTests(unittest.TestCase):
    def test_saved_rdm_profile_is_matched_on_the_next_import(self):
        with tempfile.TemporaryDirectory() as folder:
            path = save_profile(profile_for_rdm(WASH, RIG[0]), folder)
            self.assertIn("RDM 009B-0102-P1", path.name)
            profiles, problems = load_profiles([folder])
            self.assertEqual(problems, [])
            rows = review(EnterprisePatch(), RIG, 8, profiles)
            self.assertTrue(all(row.ready for row in rows))

    def test_unreadable_files_are_reported_not_used(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "broken.json").write_text("{", encoding="utf-8")
            profiles, problems = load_profiles([folder])
        self.assertEqual(profiles, [])
        self.assertEqual(len(problems), 1)

    def test_binding_checks_footprint_and_identity(self):
        with self.assertRaisesRegex(ValueError, "19"):
            profile_for_rdm(dict(WASH, footprint=7, channels={"Dimmer": 1}), RIG[0])
        with self.assertRaises(ValueError):
            profile_for_rdm(WASH, {"uid": "x", "footprint": 19})


if __name__ == "__main__":
    unittest.main()
