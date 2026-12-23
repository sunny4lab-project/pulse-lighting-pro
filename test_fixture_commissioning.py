"""Commissioning readiness: guided plans, service-channel protection, safe-frame evidence classes,
RDM discovery on a line that is silent at first, and the Mac redraw nudge. Simulated only."""
import os
import sys
import unittest
from types import SimpleNamespace

from fixture_commissioning import (FAIL, PASS, PHYSICAL, SIMULATED, SKIP, CommissioningRecord, fixture_plan,
                                   group_plan)
from patch_engine import Fixture
from rdm_discovery import BROADCAST, UNMUTE, RdmDiscovery, SimulatedRdmBus
import safe_frame
from safe_frame import accept, check_review, command_conflict, evidence_class, operator_value, propose

# The 19-channel personality of the Mac Mini rig, as recovered from the original Lightkey project.
CHANNELS = {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "MovementSpeed": 5, "Zoom": 6, "Dimmer": 7,
            "Red": 8, "Green": 9, "Blue": 10, "White": 11, "Linear CTO": 12, "Static Effect": 13,
            "Dynamic Effect": 14, "Effect Speed": 15, "Background R": 16, "Background G": 17,
            "Background B": 18, "Reset Zoom / Reset": 19}
PROFILE = {"footprint": 19, "channels": CHANNELS, "protected": [19], "intensity": [7, 8, 9, 10, 11],
           "ranges": {"19": [[0, 244, "Reset Zoom"], [245, 255, "Reset"]], "13": [[0, 127, "Static Effect"]]},
           "defaults_checked": "Lightkey Defaults Preset checked: no default values stored for MH25…MH32 (8 fixtures)"}
SAFE = (128, 0, 64, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)     # test values, not the fixture's
ALLOWED = {"Dimmer": [0, 255], "Pan": [8192, 57343], "Tilt": [4096, 32767], "Red": [0, 255],
           "Green": [0, 255], "Blue": [0, 255], "White": [0, 200], "Zoom": [0, 255]}


def head(name="MH25", address=1, group="Moving heads"):
    return Fixture(name, 1, address, 19, dict(CHANNELS), group)


def entry():
    return SimpleNamespace(safe_slots=SAFE)


class PlanTests(unittest.TestCase):
    def test_single_fixture_plan_stays_inside_the_review_and_never_drives_service_slots(self):
        fixture = head()
        steps = fixture_plan(fixture, entry(), ALLOWED, protected=[19])
        categories = [s.category for s in steps]
        for needed in ("Safe frame", "Intensity", "Colour", "Movement", "Beam", "Effects", "Service channels",
                       "Blackout"):
            self.assertIn(needed, categories)
        for step in steps:
            for attribute, level in step.values.get("MH25", {}).items():
                self.assertNotIn(attribute, ("Reset Zoom / Reset", "Static Effect", "Linear CTO"))
                self.assertTrue(0 <= level <= 255)
                if attribute in ALLOWED and attribute not in ("Pan", "Tilt"):
                    low, high = ALLOWED[attribute]
                    self.assertTrue(low <= level <= high, (step.id, attribute, level))
            levels = step.values.get("MH25", {})
            for move in ("Pan", "Tilt"):
                if move in levels:
                    value = levels[move] * 256 + levels[move + "Fine"]
                    self.assertTrue(ALLOWED[move][0] <= value <= ALLOWED[move][1], (step.id, value))
        first = steps[0].values["MH25"]
        self.assertEqual((first["Pan"], first["PanFine"], first["Tilt"], first["Dimmer"]), (128, 0, 64, 0))
        service = next(s for s in steps if s.category == "Service channels")
        self.assertIn("slot 19 Reset Zoom / Reset", service.held)
        effects = next(s for s in steps if s.category == "Effects")
        self.assertIn("Static Effect", effects.held)
        self.assertIn("MovementSpeed", effects.held)       # not in the review: held, not guessed
        self.assertTrue(next(s for s in steps if s.category == "Blackout").blackout)

    def test_static_fixture_without_movement_gets_no_movement_steps(self):
        par = Fixture("Par", 1, 200, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4})
        steps = fixture_plan(par, SimpleNamespace(safe_slots=(0, 0, 0, 0)),
                             {"Dimmer": [0, 255], "Red": [0, 255], "Green": [0, 255], "Blue": [0, 255]})
        self.assertNotIn("Movement", [s.category for s in steps])
        lit = next(s for s in steps if s.id == "I3").values["Par"]
        self.assertEqual((lit["Dimmer"], lit["Red"], lit["Green"], lit["Blue"]), (255, 255, 255, 255))
        with self.assertRaises(ValueError):
            fixture_plan(par, SimpleNamespace(safe_slots=(0, 0, 0, 0)), {"Red": [0, 255]})

    def test_group_plan_lights_one_fixture_at_a_time_for_the_address_check(self):
        rig = [head(f"MH{25 + i}", 1 + 19 * i) for i in range(8)]
        steps = group_plan(rig, {f.name: entry() for f in rig}, {f.name: ALLOWED for f in rig})
        checks = [s for s in steps if s.category == "Address check"]
        self.assertEqual(len(checks), 8)
        for check, fixture in zip(checks, rig):
            lit = [name for name, levels in check.values.items() if levels["Dimmer"] > 0]
            self.assertEqual(lit, [fixture.name])

    def test_results_are_the_operators_and_say_which_output_they_were_seen_on(self):
        steps = fixture_plan(head(), entry(), ALLOWED, protected=[19])
        record = CommissioningRecord("MH25", steps, operator="Sam (Lighting Engineer)", clock=lambda: 0)
        held = next(s for s in steps if s.held)
        with self.assertRaises(ValueError):
            record.record(held.id, PASS, SIMULATED)
        record.record(held.id, SKIP, SIMULATED)
        for step in steps:
            if not step.held:
                record.record(step.id, PASS, SIMULATED)
        self.assertEqual(record.outcome(), "Rehearsed only: not physical verification")
        for step in steps:
            if not step.held:
                record.record(step.id, PASS, PHYSICAL)
        self.assertTrue(record.outcome().startswith("Physically accepted"))
        record.record("I1", FAIL, PHYSICAL, "flicker at 25 %")
        self.assertEqual(record.outcome(), "1 step(s) failed")
        self.assertIn("flicker at 25 %", record.to_markdown())
        with self.assertRaises(ValueError):
            CommissioningRecord("MH25", steps, operator="")


class SafeFrameEvidenceTests(unittest.TestCase):
    def test_classes_and_the_defaults_preset_note(self):
        rows = propose(head(), PROFILE, "Lightkey")
        classes = [evidence_class(row) for row in rows]
        self.assertEqual(classes.count("Verified"), 1)          # dimmer rule
        self.assertEqual(classes.count("Suggested"), 4)         # RGBW declared intensity
        self.assertEqual(classes.count("Missing"), 14)
        self.assertIn("no default values stored for MH25…MH32", rows[0]["evidence"])

    def test_a_protected_channel_whose_commands_cover_every_value_is_flagged(self):
        rows = propose(head(), PROFILE, "Lightkey")
        self.assertTrue(rows[18].get("anomaly"))
        self.assertIn("no idle value", rows[18]["evidence"])
        self.assertEqual(rows[18]["status"], "missing")             # flagged, never filled in
        narrow = dict(PROFILE, ranges={"19": [[251, 255, "Reset"]]})
        rows = propose(head(), narrow, "Lightkey")
        self.assertFalse(rows[18].get("anomaly"))
        self.assertEqual((rows[18]["status"], rows[18]["value"]), ("unverified", 0))   # gap below: suggested only

    def test_service_channel_value_inside_a_documented_command_needs_a_cited_source(self):
        self.assertEqual(command_conflict(PROFILE, 19, 0), "Reset Zoom (0–244)")
        self.assertIsNone(command_conflict(PROFILE, 13, 0))      # not a protected slot
        rows = propose(head(), PROFILE, "Lightkey")
        with self.assertRaises(ValueError):
            operator_value(rows[18], 0, "", PROFILE)
        operator_value(rows[18], 0, "Manual p. 7, CH19 0–244 no function", PROFILE)
        self.assertEqual(evidence_class(rows[18]), "Operator-entered")
        self.assertIn("overrides the profile's 'Reset Zoom (0–244)'", rows[18]["evidence"])
        with self.assertRaises(ValueError):
            operator_value(rows[6], 10, "chart", PROFILE)         # dimmer stays 0
        for row in rows:
            if row["status"] not in ("rule", "documented", "confirmed"):
                operator_value(row, 0, "test chart", PROFILE)
        slots, review = accept(rows)
        check_review(review, slots, "MH25")
        review[18]["source"] = ""
        with self.assertRaisesRegex(ValueError, "without a cited source"):
            check_review(review, slots, "MH25")


class FlakyLine(SimulatedRdmBus):
    """A line whose first exchanges are lost, as just after the port opens."""

    def __init__(self, fixtures, lost):
        super().__init__(fixtures)
        self.lost = lost
        self.unmutes = 0

    def exchange(self, packet):
        destination = int.from_bytes(packet[3:9], "big")
        if destination == BROADCAST and packet[20] == 0x10 and int.from_bytes(packet[21:23], "big") == UNMUTE:
            self.unmutes += 1
        if self.lost:
            self.lost -= 1
            return None
        return super().exchange(packet)


class RdmReliabilityTests(unittest.TestCase):
    RIG = {0x009B00000001 + n: dict(model_id=1, footprint=19, address=1 + 19 * n) for n in range(8)}

    def test_fixtures_left_muted_are_unmuted_even_if_one_broadcast_is_lost(self):
        bus = FlakyLine(self.RIG, lost=1)
        bus.muted = set(self.RIG)                  # an interrupted earlier scan left them muted
        found = RdmDiscovery(0x454E00000001, bus.exchange).discover_uids()
        self.assertEqual(found, sorted(self.RIG))

    def test_a_line_silent_at_first_is_scanned_again_instead_of_reporting_nothing(self):
        bus = FlakyLine(self.RIG, lost=5)          # unmutes and the first branch queries are lost
        client = RdmDiscovery(0x454E00000001, bus.exchange)
        self.assertEqual(client.discover_uids(), sorted(self.RIG))
        self.assertGreaterEqual(client.silent_retries, 1)

    def test_an_empty_line_still_ends_quickly(self):
        client = RdmDiscovery(0x454E00000001, SimulatedRdmBus({}).exchange)
        self.assertEqual(client.discover_uids(), [])
        self.assertEqual(client.silent_retries, 2)
        self.assertLessEqual(client.queries, 3)


@unittest.skipIf(sys.platform == "darwin" and os.environ.get("CI"), "Tk console tests run on Linux and Windows")
class GuiTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            raise unittest.SkipTest(f"No display: {exc}")
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()

    def test_guide_rehearses_without_arming_and_tags_results_as_simulated(self):
        from enterprise_pool import EnterprisePatch
        from fixture_commissioning_workspace import open_fixture_commissioning
        from programmer import ProgrammerHistory
        patch = EnterprisePatch()
        for i in range(2):
            patch.add(head(f"MH{25 + i}", 1 + 19 * i))
        black = []
        app = SimpleNamespace(r=self.root, patch=patch, history=ProgrammerHistory(), installation_session=None,
                              operators=SimpleNamespace(session=("Sam", "Lighting Engineer")),
                              refresh_table=lambda: None)
        app.programmer_state = lambda: ({n: dict(v) for n, v in patch.levels.items()}, {})
        app.set_black = lambda value: (black.append(value), setattr(patch, "blackout", value))
        installation = SimpleNamespace(entries={n: entry() for n in patch.fixtures},
                                       allowed={n: ALLOWED for n in patch.fixtures})
        window = open_fixture_commissioning(app, installation, parent=self.root)
        try:
            self.assertEqual(window.subject.get(), "MH-001 · U1.001")      # ID and address, not the long name
            window.start()
            window.tree.selection_set("I3")
            self.root.update()
            window.apply_step()
            self.assertEqual(patch.levels["MH25"]["Dimmer"], 255)
            self.assertEqual(patch.levels["MH26"]["Dimmer"], 0)        # the other head stays at its safe frame
            self.assertEqual(patch.levels["MH26"]["Pan"], 128)
            self.assertEqual(black, [False])                           # rehearsal only: nothing armed
            window.record(PASS)
            result = window.state_["record"].results["I3"]
            self.assertEqual((result["result"], result["mode"]), (PASS, SIMULATED))
            window.blackout_now()
            self.assertTrue(patch.blackout)
            window.kind.set("Group")
            window.subject.set("All reviewed fixtures")
            window.start()
            self.assertEqual(len([s for s in window.state_["steps"] if s.category == "Address check"]), 2)
        finally:
            window.destroy()

    def test_mac_redraw_nudge_restores_the_page_width(self):
        import tkinter as tk
        from enterprise_theme import redraw_scrolled
        canvas = tk.Canvas(self.root, yscrollcommand=lambda *_: None)
        inner = tk.Frame(canvas, width=300, height=200)
        item = canvas.create_window(0, 0, window=inner, anchor="nw", width=300)
        canvas.pack()
        self.root.update()
        redraw_scrolled(canvas, nudge=True)
        self.assertEqual(int(float(canvas.itemcget(item, "width"))), 301)
        self.root.after(80)
        self.root.update()
        self.assertEqual(int(float(canvas.itemcget(item, "width"))), 300)


if __name__ == "__main__":
    unittest.main()
