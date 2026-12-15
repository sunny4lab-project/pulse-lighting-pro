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
from quick_output import LiveOutput, assumed_slots, auto_assign, auto_config, home_frame, live_ranges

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
    def test_home_frame_needs_no_operator_input(self):
        slots, rows = home_frame(head(), RIG, "Lightkey")
        self.assertEqual(slots[:4], [128, 0, 128, 0])            # pan / tilt centre
        self.assertEqual(slots[6], 0)                            # dimmer always off
        self.assertEqual(slots[7:11], [0, 0, 0, 0])              # colour dark
        self.assertEqual(slots[18], 0)
        self.assertTrue(rows[18].get("assumed"))                 # every value is labelled a command
        self.assertTrue(all(row["status"] == "auto" for row in rows))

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

    def test_heads_never_positioned_start_centred(self):
        self.patch.levels["MH25"].update(Pan=0, PanFine=0, Tilt=0, TiltFine=0)     # an old show
        self.patch.levels["MH26"].update(Pan=10, Tilt=0)                           # positioned: kept
        live = LiveOutput(self.app)
        self.assertTrue(live.start(), live.message)
        self.assertEqual((self.patch.levels["MH25"]["Pan"], self.patch.levels["MH25"]["Tilt"]), (128, 128))
        self.assertEqual(self.patch.levels["MH26"]["Pan"], 10)
        self.assertIn("1 head(s) centred", live.message)
        live.stop()

    def test_refused_without_permission_or_interface(self):
        self.app.command_allowed = lambda *_a, **_k: False
        live = LiveOutput(self.app)
        self.assertFalse(live.start())
        self.assertIn("Sign in", live.message)
        self.app.command_allowed = lambda *_a, **_k: True
        self.app.hardware = FakeHardware()
        self.assertFalse(live.start())
        self.assertIn("assign one in Hardware", live.message)

    def test_assumed_service_slots_are_reported_not_blocking(self):
        config = auto_config(self.patch, {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}})
        self.assertEqual(assumed_slots(config), [])              # no profile: slot 19 named Reset -> 0
        with mock.patch("safe_frame.profile_for", return_value=(RIG, "Lightkey")):
            config = auto_config(self.patch, {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}})
        self.assertEqual(assumed_slots(config), [("MH25", 19), ("MH26", 19)])


if __name__ == "__main__":
    unittest.main()
