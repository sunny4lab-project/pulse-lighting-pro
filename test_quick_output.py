"""Live output without prompts: automatic home frames, configuration, interface assignment and
the Output / Blackout cycle. Art-Net to this machine (loopback), never physical hardware."""
import os
import socket
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from patch_engine import Fixture, Patch
from quick_output import (LiveOutput, ServiceHoldNeeded, apply_holds, ask_service_holds, auto_assign, auto_config,
                          home_frame, hold_key, live_ranges, load_holds, save_hold, unverified_slots)

CHANNELS = {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "MovementSpeed": 5, "Zoom": 6, "Dimmer": 7,
            "Red": 8, "Green": 9, "Blue": 10, "White": 11, "Linear CTO": 12, "Static Effect": 13,
            "Dynamic Effect": 14, "Effect Speed": 15, "Background R": 16, "Background G": 17,
            "Background B": 18, "Reset Zoom / Reset": 19}
RIG = {"manufacturer": "Betopper", "model": "LM0740D copy", "footprint": 19, "channels": CHANNELS,
       "protected": [19], "intensity": [7, 8, 9, 10, 11],
       "ranges": {"19": [[0, 244, "Reset Zoom"], [245, 255, "Reset"]]}}


def head(name="MH25", address=1):
    return Fixture(name, 1, address, 19, dict(CHANNELS), "Moving heads")


class HomeFrameTests(unittest.TestCase):
    def test_home_frame_needs_no_operator_input_except_a_slot_with_no_idle_value(self):
        slots, rows = home_frame(head(), RIG, "Lightkey")
        self.assertEqual(slots[:4], [128, 0, 128, 0])            # pan / tilt centre
        self.assertEqual(slots[6], 0)                            # dimmer always off
        self.assertEqual(slots[7:11], [0, 0, 0, 0])              # colour dark
        self.assertIsNone(slots[18])                             # never silently 0
        self.assertTrue(rows[18]["needs_hold"] and rows[18]["unverified"])
        key = hold_key(RIG, head(), 19)
        slots, rows = home_frame(head(), RIG, "Lightkey", {key: {"value": 0, "note": "owner's choice"}})
        self.assertEqual(slots[18], 0)
        self.assertIn("UNVERIFIED", rows[18]["evidence"])
        self.assertIn("Reset Zoom (0–244)", rows[18]["evidence"])
        from safe_frame import evidence_class
        self.assertEqual(evidence_class(rows[18]), "Unverified")

    def test_service_channel_avoids_documented_commands(self):
        profile = dict(RIG, ranges={"19": [[0, 9, "Reset all"], [10, 20, "Lamp on"]]})
        slots, rows = home_frame(head(), profile, "test")
        self.assertEqual(slots[18], 21)
        self.assertFalse(rows[18].get("assumed"))
        slots, _rows = home_frame(head(), None, "")              # no profile at all: still a frame
        self.assertEqual(len(slots), 19)
        self.assertEqual(slots[6], 0)

    def test_live_ranges_never_include_service_or_custom_channels(self):
        ranges = live_ranges(head())
        self.assertEqual(ranges["Pan"], [0, 65535])
        self.assertEqual(ranges["Dimmer"], [0, 255])
        for name in ("Reset Zoom / Reset", "Static Effect", "Linear CTO", "Background R"):
            self.assertNotIn(name, ranges)


class ProfileMatchTests(unittest.TestCase):
    def test_the_saved_copy_with_evidence_wins_over_an_rdm_copy_of_the_same_layout(self):
        from safe_frame import profile_for
        rdm_copy = SimpleNamespace(origin="yours", profile={"model": RIG["model"], "footprint": 19,
                                                            "channels": CHANNELS, "rdm": {"personality": 1}})
        lightkey = SimpleNamespace(origin="yours", profile=RIG)
        profile, source = profile_for(head(), {}, [rdm_copy, lightkey])
        self.assertEqual(profile["protected"], [19])
        self.assertIn("your profile", source)
        two = [lightkey, SimpleNamespace(origin="yours", profile=dict(RIG))]
        self.assertIsNone(profile_for(head(), {}, two)[0])        # two candidates with evidence: no guess


class FakeHardware:
    def __init__(self, routes=None, devices=None):
        self.lock = threading.Lock()
        self.assignments, self.devices, self._routes = {}, devices or {}, routes or {}

    def routes(self):
        return dict(self._routes), {}

    def assign(self, key, universe):
        self.assignments[universe] = SimpleNamespace(key=key)


class AssignTests(unittest.TestCase):
    def test_identified_interfaces_are_assigned_to_patched_universes(self):
        device = SimpleNamespace(key="case:1", present=True, identified=True, drivers=("ENTTEC",),
                                 title="ENTTEC DMX USB Pro")
        unknown = SimpleNamespace(key="port:x", present=True, identified=False, drivers=(), title="Serial")
        hardware = FakeHardware(devices={"case:1": device, "port:x": unknown})
        self.assertEqual(auto_assign(hardware, {1, 2}), [(1, "ENTTEC DMX USB Pro")])
        self.assertEqual(auto_assign(hardware, {1}), [])         # already assigned


class LiveOutputTests(unittest.TestCase):
    def setUp(self):
        import mock_ports
        mock_ports.hold(self)
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            raise unittest.SkipTest(f"No display: {exc}")
        self.root.withdraw()
        self.config = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.config.name, "LOCALAPPDATA": self.config.name})
        self.env.start()
        self.patch = Patch()
        self.patch.add(head("MH25", 1))
        self.patch.add(head("MH26", 20))
        save_hold(hold_key(None, head(), 19), 0, "test layout")     # slot 19 is named Reset
        self.app = SimpleNamespace(
            r=self.root, patch=self.patch, cues={}, faders={}, flashes=set(), group_masters={},
            master=SimpleNamespace(get=lambda: 100), bench_connected=False, installation_fault=None,
            hardware=FakeHardware(routes={"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}),
            command_allowed=lambda *_a, **_k: True)
        self.receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.receiver.bind(("127.0.0.1", 6454))
        self.receiver.settimeout(.2)

    def tearDown(self):
        self.receiver.close()
        self.env.stop()
        self.config.cleanup()
        self.root.destroy()

    def frame(self, until, seconds=2.0):
        end = time.monotonic() + seconds
        last = None
        while time.monotonic() < end:
            self.root.update()
            try:
                last = self.receiver.recv(1024)[-512:]
            except socket.timeout:
                continue
            if until(last):
                return last
        self.fail(f"Expected frame not received; last {list(last[:20]) if last else None}")

    def test_output_on_blackout_release_patch_change_and_off(self):
        live = LiveOutput(self.app)
        self.patch.blackout = True
        self.assertTrue(live.start(), live.message)
        self.assertTrue(self.app.live_output_active)
        home = self.frame(lambda f: f[0] == 128 and f[6] == 0)   # home frame while blacked out
        self.assertEqual(home[18], 0)
        self.patch.set_level(["MH25"], "Dimmer", 200)
        self.patch.set_level(["MH25"], "Red", 255)
        self.patch.set_level(["MH25"], "Reset Zoom / Reset", 250)  # never transmitted
        self.patch.blackout = False                             # release: levels at once, no prompt
        lit = self.frame(lambda f: f[6] == 200 and f[7] == 255)
        self.assertEqual(lit[18], 0)
        self.assertEqual(lit[0], 128)                            # new fixtures start centred
        self.patch.blackout = True
        self.frame(lambda f: f[6] == 0 and f[7] == 0)
        self.assertTrue(live.running)                            # blackout keeps output running
        self.patch.add(Fixture("Par", 1, 200, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "Front"))
        self.frame(lambda f: f[0] == 128, seconds=1)
        self.root.after(100)
        self.root.update()
        self.assertTrue(live.running)                            # rebuilt for the new patch
        self.assertIn("Par", live.installation.entries)
        live.stop()
        self.assertFalse(self.app.live_output_active)

    def test_configuration_is_kept_and_a_reviewed_one_is_never_replaced(self):
        from installation_store import load_remembered, remember
        live = LiveOutput(self.app)
        self.assertTrue(live.start(), live.message)
        live.stop()
        self.assertTrue(load_remembered()["automatic"])
        reviewed = auto_config(self.patch, {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}})
        reviewed.pop("automatic")
        for record in reviewed["fixtures"]:
            record.pop("automatic")
        remember(reviewed)
        self.assertTrue(live.start(), live.message)
        self.assertNotIn("automatic", live.config)               # the reviewed one is used
        live.stop()
        self.assertNotIn("automatic", load_remembered())

    def test_a_reviewed_range_is_a_soft_limit_in_live_control(self):
        from installation_store import remember
        reviewed = auto_config(self.patch, {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}})
        reviewed.pop("automatic")
        for record in reviewed["fixtures"]:
            record.pop("automatic")
            record["ranges"]["Tilt"] = record["entry"]["movement_limits"]["Tilt"] = [8192, 57343]
        remember(reviewed)
        live = LiveOutput(self.app)
        self.patch.blackout = False
        self.assertTrue(live.start(), live.message)
        self.patch.levels["MH25"].update(Tilt=0, TiltFine=0, Dimmer=100)
        clamped = self.frame(lambda f: f[6] == 100)
        self.assertEqual((clamped[2], clamped[3]), (32, 0))     # 8192: the reviewed minimum
        self.assertTrue(live.running)
        live.stop()

    def test_programmed_zero_positions_are_kept_and_reported(self):
        self.patch.levels["MH25"].update(Pan=0, PanFine=0, Tilt=0, TiltFine=0)     # programmed at 0
        live = LiveOutput(self.app)
        self.patch.blackout = True
        self.assertTrue(live.start(), live.message)
        self.assertEqual((self.patch.levels["MH25"]["Pan"], self.patch.levels["MH25"]["Tilt"]), (0, 0))
        self.assertEqual(self.patch.levels["MH26"]["Pan"], 128)  # untouched default of a new fixture
        self.assertIn("1 head(s) stored at pan/tilt 0", live.message)
        self.patch.levels["MH25"]["Dimmer"] = 50
        self.patch.blackout = False
        released = self.frame(lambda f: f[6] == 50)
        self.assertEqual(list(released[:4]), [0, 0, 0, 0])      # released exactly as programmed
        live.stop()

    def test_refused_without_permission_or_interface(self):
        self.app.command_allowed = lambda *_a, **_k: False
        live = LiveOutput(self.app)
        self.assertFalse(live.start())
        self.assertIn("Sign in", live.message)
        self.assertTrue(live.needs_sign_in)          # the header opens the sign-in window
        self.app.command_allowed = lambda *_a, **_k: True
        self.app.hardware = FakeHardware()
        self.assertFalse(live.start())
        self.assertIn("assign one in Hardware", live.message)

    def test_service_slot_without_idle_value_needs_one_stored_hold(self):
        route = {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}
        par = Patch()
        par.add(Fixture("Par", 1, 1, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}))
        self.assertEqual(unverified_slots(auto_config(par, route)), [])          # nothing to ask
        with self.assertRaises(ServiceHoldNeeded) as raised:     # named "Reset", nothing documented
            auto_config(self.patch, route, holds={})
        self.assertEqual(len(raised.exception.needed), 1)        # one question per fixture type
        self.assertEqual(raised.exception.needed[0]["model"], "19-channel fixture")
        with mock.patch("safe_frame.profile_for", return_value=(RIG, "Lightkey")):
            with self.assertRaises(ServiceHoldNeeded) as raised:
                auto_config(self.patch, route)
            self.assertEqual(raised.exception.needed[0]["fixtures"], ["MH25", "MH26"])
            live = LiveOutput(self.app)
            self.assertFalse(live.start())
            self.assertEqual(len(live.pending_holds), 1)
            dialog = ask_service_holds(self.app, live.pending_holds, parent=self.root)
            item, value, note = dialog.entries[0]
            value.set("")
            dialog.save()                                        # empty: refused, nothing stored
            self.assertNotIn(item["key"], load_holds())
            value.set("0")
            note.set("Owner: held at 0 for the MH25 test")
            dialog.save()
            self.assertEqual(load_holds()[item["key"]]["value"], 0)
            config = auto_config(self.patch, route)
            self.assertEqual(unverified_slots(config), [("MH25", 19), ("MH26", 19)])
            self.assertTrue(live.start(), live.message)
            self.assertIn("UNVERIFIED hold on 2 service slot(s)", live.message)
            live.stop()

    def test_a_reviewed_value_without_a_source_is_not_trusted_on_such_a_slot(self):
        route = {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}
        with mock.patch("safe_frame.profile_for", return_value=(dict(RIG, ranges={"19": [[251, 255, "Reset"]]}), "x")):
            legacy = auto_config(self.patch, route)              # like the Mac's typed configuration
        for record in legacy["fixtures"]:
            record.pop("safe_review")
        with mock.patch("safe_frame.profile_for", return_value=(RIG, "Lightkey")):
            with self.assertRaises(ServiceHoldNeeded):
                apply_holds(legacy, self.patch, {}, [])
            save_hold(hold_key(RIG, head(), 19), 7, "test")
            applied = apply_holds(legacy, self.patch, {}, [])
        self.assertEqual(applied["fixtures"][0]["entry"]["safe_slots"][18], 7)
        self.assertEqual(legacy["fixtures"][0]["entry"]["safe_slots"][18], 0)   # the stored one is untouched

if __name__ == "__main__":
    unittest.main()


class OutputMemoryTests(unittest.TestCase):
    def test_output_freezes_the_show_and_restores_the_collector(self):
        import gc
        import quick_output
        before = gc.get_threshold()
        self.addCleanup(gc.unfreeze)
        quick_output.settle_memory()
        try:
            self.assertGreater(gc.get_freeze_count(), 0)
            self.assertEqual(gc.get_threshold()[2], 100)
            quick_output.settle_memory()                 # a restart while live keeps the saved values
            made = [{"n": n} for n in range(5000)]
            held = gc.get_freeze_count()
            quick_output.tidy_memory()                   # what a show gathers is set aside, so no later clean-up looks through it
            self.assertGreater(gc.get_freeze_count(), held)
            self.assertLess(len(gc.get_objects(generation=2)), 2000)
        finally:
            quick_output.release_memory()
        self.assertEqual(gc.get_freeze_count(), 0)
        self.assertEqual(gc.get_threshold(), before)


class DialogGuardTests(unittest.TestCase):
    def test_a_native_dialog_extends_the_watchdog_only_while_it_is_open(self):
        import quick_output
        calls = []
        live = mock.Mock()
        live.redraw_guard.side_effect = lambda active: calls.append(("guard", active))
        live.keepalive.side_effect = lambda: calls.append(("keepalive",))
        with mock.patch.object(quick_output, "_GUARD_APP", [mock.Mock(live_output=live)]):
            dialog = quick_output.guard_dialog(lambda **kw: calls.append(("dialog", kw)) or "/tmp/show.json")
            self.assertEqual(dialog(title="Open"), "/tmp/show.json")
            failing = quick_output.guard_dialog(mock.Mock(side_effect=RuntimeError("closed")))
            with self.assertRaises(RuntimeError):
                failing()
        self.assertEqual(calls[:5], [("keepalive",), ("guard", True), ("dialog", {"title": "Open"}),
                                     ("keepalive",), ("guard", False)])
        self.assertEqual(calls[-1], ("guard", False))              # restored even when the dialog fails

    def test_the_console_installs_the_guard_on_tk_dialogs(self):
        import quick_output
        from tkinter import filedialog, messagebox
        quick_output.install_dialog_guard(mock.Mock())
        self.assertTrue(hasattr(filedialog.askopenfilename, "__wrapped__"))
        self.assertTrue(hasattr(messagebox.askyesno, "__wrapped__"))
