"""Effects, Pixel Map and the physical DMX path share one resolved lighting state."""
import socket
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch as mock_patch

from installation_output import Installation, InstallationOutput
from lighting_state import color_effect, resolve, resolve_app
from patch_engine import Fixture, Patch
from virtual_beams import aim_angles

SPOT = {"Dimmer": 1, "Pan": 2, "PanFine": 3, "Tilt": 4, "TiltFine": 5, "Red": 6, "Green": 7, "Blue": 8,
        "Strobe": 9, "Gobo": 10, "Prism": 11}
WASH = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}


class Var:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


def record(name, universe, channels, safe, ranges, movement=None, limits=None):
    return {"entry": {"name": name, "universe": universe, "address": 1, "group": "Stage",
                      "profile": {"model": "Reviewed " + name, "manufacturer": "Bench", "footprint": len(channels),
                                  "channels": channels},
                      "safe_slots": safe, "movement_limits": movement or {}, "channel_limits": limits or {}},
            "chart": "test chart", "ranges": ranges}


class Rig(unittest.TestCase):
    def setUp(self):
        self.patch = Patch()
        self.patch.add(Fixture("Spot", 1, 1, len(SPOT), dict(SPOT), "Stage"))
        self.patch.add(Fixture("Wash", 2, 1, len(WASH), dict(WASH), "Stage"))
        spot_ranges = {"Dimmer": [0, 255], "Pan": [0, 65535], "Tilt": [8192, 57343], "Red": [0, 255],
                       "Green": [0, 255], "Blue": [0, 255], "Strobe": [0, 200], "Gobo": [0, 255], "Prism": [0, 255]}
        self.config = {"fixtures": [
            record("Spot", 1, SPOT, [0, 128, 0, 128, 0, 0, 0, 0, 0, 0, 0], spot_ranges,
                   movement={"Pan": [0, 65535], "Tilt": [8192, 57343]}, limits={"Strobe": [0, 200]}),
            record("Wash", 2, WASH, [0, 0, 0, 0], {"Dimmer": [0, 255], "Red": [0, 255], "Green": [0, 255],
                                                  "Blue": [0, 255]})],
            "routes": {"1": {"protocol": "Art-Net", "host": "127.0.0.1"},
                       "2": {"protocol": "sACN", "host": "127.0.0.1"}}}
        self.plan = Installation(self.patch, self.config)
        self.patch.blackout = False
        for name, attribute, value in (("Spot", "Dimmer", 255), ("Spot", "Pan", 100), ("Spot", "Tilt", 128),
                                       ("Spot", "Red", 10), ("Spot", "Strobe", 150), ("Spot", "Gobo", 40),
                                       ("Spot", "Prism", 9), ("Wash", "Dimmer", 255), ("Wash", "Blue", 77)):
            self.patch.set_level([name], attribute, value)
        self.app = SimpleNamespace(patch=self.patch, cues={}, faders={}, flashes=set(), group_masters={},
                                   master=Var(100), pattern=Var("Static"), effect_rate=Var(.5), effect_depth=Var(40),
                                   effect_spread=Var(0), effect_phase=Var(0), preview_effect_name=None,
                                   effect_start=time.monotonic(), pixel_layer=None,
                                   director_look={"Red": 255}, director_override=Var(False))

    def snapshot_at(self, elapsed):
        # Exactly `elapsed` seconds into the effect: the clock is frozen for the snapshot, so two
        # snapshots at the same time compare equal on a slow runner too (macOS CI: Red 208 vs 209).
        now = 1000.0
        self.app.effect_start = now - elapsed
        with mock_patch("installation_output.time.monotonic", return_value=now):
            return self.plan.snapshot(self.app)


class ResolvedStateTests(Rig):
    def test_reviewed_strobe_is_transmitted_and_unreviewed_strobe_is_refused(self):
        self.patch.set_level(["Spot"], "Strobe", 150)
        self.assertEqual(self.snapshot_at(0)["Spot"]["Strobe"], 150)
        bad = dict(self.config)
        bad["fixtures"] = [dict(self.config["fixtures"][0], ranges=dict(self.config["fixtures"][0]["ranges"],
                                                                         Strobe=[0, 255])), self.config["fixtures"][1]]
        with self.assertRaisesRegex(ValueError, "strobe limit"):
            Installation(self.patch, bad)
        no_limit = dict(self.config["fixtures"][0])
        no_limit["entry"] = dict(no_limit["entry"], channel_limits={})
        with self.assertRaises(ValueError):
            Installation(self.patch, dict(self.config, fixtures=[no_limit, self.config["fixtures"][1]]))
        self.patch.set_level(["Spot"], "Strobe", 230)          # above the reviewed 200 limit
        with self.assertRaisesRegex(ValueError, "Strobe is outside the reviewed range"):
            self.snapshot_at(0)

    def test_service_slots_stay_protected(self):
        broken = dict(self.config["fixtures"][1], ranges={"Dimmer": [0, 255], "Reset": [0, 255]})
        with self.assertRaisesRegex(ValueError, "Service slots are protected"):
            Installation(self.patch, dict(self.config, fixtures=[self.config["fixtures"][0], broken]))

    def test_static_state_is_the_programmer(self):
        snap = self.snapshot_at(0)
        self.assertEqual(snap["Spot"]["Pan"], 100 * 256)
        self.assertEqual((snap["Spot"]["Strobe"], snap["Spot"]["Gobo"], snap["Spot"]["Prism"]), (150, 40, 9))
        self.assertEqual(snap["Wash"]["Blue"], 77)

    def test_movement_reaches_the_frame_and_matches_the_visualizer(self):
        self.app.pattern.set("Circle")
        snap = self.snapshot_at(.25)
        self.assertNotEqual(snap["Spot"]["Pan"], 100 * 256)
        frames = self.plan.plan.encode(snap)
        self.assertEqual(frames[1][1], snap["Spot"]["Pan"] >> 8)
        self.assertEqual(frames[1][2], snap["Spot"]["Pan"] & 255)
        # The Visualizer aims from the resolved values exactly as the old preview aimed with motion.
        from show_engine import movement_positions
        (motion,) = movement_positions(1, .25, "Circle", .5, 40, 0, 0, start=0, total=1)
        values, _level, _changed = resolve(self.patch, {"Spot": 255}, .25, pattern="Circle", rate=.5, depth=40,
                                           spread=0, phase=0)["Spot"]
        limits = (0, 540, 0, 270)
        resolved = aim_angles(values, None, 0, limits)
        legacy = aim_angles(self.patch.levels["Spot"], motion, 0, limits)
        for a, b in zip(resolved, legacy):
            self.assertAlmostEqual(a, b, places=3)

    def test_effects_stay_inside_reviewed_ranges_but_programmer_values_do_not_get_a_pass(self):
        self.patch.set_level(["Spot"], "Tilt", 33)            # 33*256 = 8448, just inside 8192
        self.app.pattern.set("Sweep")
        self.app.effect_depth.set(127)
        for elapsed in (0, .5, 1.0, 1.5):
            tilt = self.snapshot_at(elapsed)["Spot"]["Tilt"]
            self.assertTrue(8192 <= tilt <= 57343)
        self.app.pattern.set("Static")
        self.patch.set_level(["Spot"], "Tilt", 0)
        with self.assertRaisesRegex(ValueError, "Tilt is outside the reviewed range"):
            self.snapshot_at(0)

    def test_colour_intensity_and_pixel_effects(self):
        self.app.preview_effect_name = "Rainbow"
        snap = self.snapshot_at(.25)
        self.assertEqual({k: snap["Spot"][k] for k in ("Red", "Green", "Blue")}, color_effect("Rainbow", .5, 0, .25))
        self.assertEqual({k: snap["Wash"][k] for k in ("Red", "Green", "Blue")}, color_effect("Rainbow", .5, 1, .25))
        self.app.preview_effect_name = "Pulse"
        dimmers = {self.snapshot_at(t)["Wash"]["Dimmer"] for t in (0, .5, 1)}
        self.assertGreater(len(dimmers), 1)
        self.app.preview_effect_name = None
        self.app.pixel_layer = lambda: {"Wash": {"Red": 10, "Green": 20, "Blue": 30}}
        snap = self.snapshot_at(0)
        self.assertEqual((snap["Wash"]["Red"], snap["Wash"]["Green"], snap["Wash"]["Blue"]), (10, 20, 30))
        self.assertEqual(snap["Spot"]["Red"], 10)              # not in the layer: programmer value

    def test_effect_phase_uses_the_whole_patch_not_a_visualizer_page(self):
        whole = resolve(self.patch, {"Spot": 255, "Wash": 255}, .3, effect="Rainbow")
        page = resolve(self.patch, {"Wash": 255}, .3, names=["Wash"], effect="Rainbow")
        self.assertEqual(whole["Wash"][0], page["Wash"][0])

    def test_blackout_stops_effects_and_director_looks_are_not_physical(self):
        self.app.preview_effect_name = "Rainbow"
        self.app.pattern.set("Circle")
        live = self.snapshot_at(.4)
        self.app.director_override.set(True)                   # Manual override
        self.assertEqual(self.snapshot_at(.4), live)           # operator effects keep running; no Director layer
        self.patch.blackout = True
        resolved = resolve_app(self.app, {"Spot": 255, "Wash": 255}, .4)
        self.assertEqual(resolved["Spot"][0], self.patch.levels["Spot"])
        self.assertEqual(resolved["Spot"][2], set())


class TransportTests(Rig):
    def setUp(self):
        import mock_ports
        mock_ports.hold(self)
        super().setUp()

    def test_art_net_and_sacn_carry_effects_and_blackout_wins(self):
        self.app.preview_effect_name = "Color Fade"
        self.app.pattern.set("Circle")
        with (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as artnet,
              socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sacn):
            for receiver, port in ((artnet, 6454), (sacn, 5568)):
                receiver.bind(("127.0.0.1", port))
                receiver.settimeout(1)
            output = InstallationOutput(self.plan)
            output.arm(confirm_simulated=True)
            safe = self.plan.plan.safe_frames()
            try:
                output.submit(self.snapshot_at(.3))            # blackout latched: safe frames only
                self.assertEqual(artnet.recv(1024)[-512:-501], safe[1][:11])
                self.assertEqual(sacn.recv(1024)[-512:-508], safe[2][:4])
                output.release_blackout(confirm_simulated=True)
                snap = self.snapshot_at(.3)
                expected = self.plan.plan.encode(snap)
                output.submit(snap)
                for receiver, universe, width in ((artnet, 1, 11), (sacn, 2, 4)):
                    for _ in range(12):
                        if receiver.recv(1024)[-512:-512 + width] == expected[universe][:width]:
                            break
                    else:
                        self.fail(f"Universe {universe} never carried the resolved effect frame")
                self.assertNotEqual(expected[2][1:4], safe[2][1:4])   # colour effect present on the wash
                output.blackout()                              # emergency blackout
                for _ in range(12):
                    if artnet.recv(1024)[-512:-501] == safe[1][:11]:
                        break
                else:
                    self.fail("Blackout did not return to the safe frame")
            finally:
                output.close()

    def test_usb_widget_and_open_dmx_frames(self):
        from hardware_drivers import OpenDmxOutput
        from output_transport import UsbOutput

        class Port:
            def __init__(self):
                self.writes = []
                self.break_condition = False

            def write(self, data):
                self.writes.append(bytes(data))
                return len(data)

            def close(self):
                pass

        self.app.preview_effect_name = "Rainbow"
        self.app.pattern.set("Figure eight")
        frames = self.plan.plan.encode(self.snapshot_at(.7))
        widget, raw = Port(), Port()
        UsbOutput(widget, 1).send(frames)
        OpenDmxOutput(raw, 1).send(frames)
        self.assertEqual(widget.writes[-1][:2], b"\x7e\x06")
        self.assertEqual(widget.writes[-1][5:5 + 11], frames[1][:11])
        self.assertEqual(raw.writes[-1][1:12], frames[1][:11])

    def test_usb_route_through_the_installation_session(self):
        from hardware_drivers import EnttecUsbProDriver
        from output_transport import UsbOutput
        written = []

        class Port:
            def write(self, data):
                written.append(bytes(data))
                return len(data)

            def close(self):
                pass

        config = dict(self.config, routes={"1": {"protocol": "ENTTEC", "port": "COM3", "case_serial": "01234567",
                                                 "firmware": "2.4"},
                                           "2": {"protocol": "sACN", "host": "127.0.0.1"}})
        plan = Installation(self.patch, config)
        self.patch.blackout = False
        port = Port()
        with mock_patch.object(EnttecUsbProDriver, "open", classmethod(lambda cls, route, u: (UsbOutput(port, u), port))):
            output = InstallationOutput(plan)
        self.app.preview_effect_name = "Random"
        output.arm(confirm_simulated=True)
        try:
            output.release_blackout(confirm_simulated=True)
            snap = plan.snapshot(self.app)
            output.submit(snap)
            expected = plan.plan.encode(snap)[1][:11]
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and not any(w[5:16] == expected for w in written):
                time.sleep(.02)
            self.assertTrue(any(w[5:16] == expected for w in written), "USB widget never carried the effect frame")
            from stage_renderer import physical_stage_values
            # The armed Visualizer decodes the frames the session recorded as sent.
            want = (snap["Spot"]["Red"], snap["Spot"]["Green"], snap["Spot"]["Blue"])
            deadline = time.monotonic() + 2
            while True:
                decoded = physical_stage_values(SimpleNamespace(installation_session=output),
                                                [self.patch.fixtures["Spot"]])["Spot"]
                got = (decoded["Red"], decoded["Green"], decoded["Blue"])
                if got == want or time.monotonic() > deadline:
                    break
                time.sleep(.02)
            self.assertEqual(got, want)
        finally:
            output.close()


if __name__ == "__main__":
    unittest.main()
