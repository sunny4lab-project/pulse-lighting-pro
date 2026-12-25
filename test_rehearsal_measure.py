"""The rehearsal's own measurements: darkness of every kind of light, expected write errors, and the second opinion."""
import array
import os
import tempfile
import types
import unittest

import observe_rehearsal as ob
import rehearsal_measure as rm

HEAD = {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Red": 4, "Strobe": 5}
PAR = {"Red": 1, "Green": 2, "Blue": 3, "Dimmer": 0}
BAR = {f"Pixel {n + 1} {c}": 3 * n + i + 1 for n in range(4) for i, c in enumerate(("Red", "Green", "Blue"))} | {"Dimmer": 0, "Red": 0, "Green": 0, "Blue": 0}
OWN = {"Pixel 1 Dimmer": 1, "Pixel 1 Red": 2, "Pixel 2 Dimmer": 3, "Pixel 2 Red": 4, "Dimmer": 0, "Red": 0}


def frame(**values):
    data = bytearray(512)
    for address, value in values.items():
        data[int(address[1:]) - 1] = value
    return bytes(data)


class BrightnessTests(unittest.TestCase):
    def test_a_dimmer_decides_when_there_is_one(self):
        self.assertEqual(rm.brightness(HEAD, 11, frame(a14=255, a11=128, a15=40)), 0)
        self.assertEqual(rm.brightness(HEAD, 11, frame(a13=7)), 7)
        self.assertEqual(rm.brightness({"Dimmer": 1, "DimmerFine": 2}, 1, frame(a2=9)), 9)

    def test_without_a_dimmer_the_brightest_colour_decides_and_the_neighbour_does_not(self):
        """The frozen version looked at the channel before the light: address + 0 - 2."""
        self.assertEqual(rm.brightness(PAR, 21, frame(a20=255, a24=255)), 0)
        for address in ("a21", "a22", "a23"):
            self.assertEqual(rm.brightness(PAR, 21, frame(**{address: 3})), 3)

    def test_every_segment_of_a_bar_is_watched(self):
        self.assertEqual(rm.brightness(BAR, 31, frame(a30=255, a43=255)), 0)
        for address in range(31, 43):
            self.assertEqual(rm.brightness(BAR, 31, frame(**{f"a{address}": 1})), 1)

    def test_a_segment_with_a_closed_dimmer_is_dark_whatever_its_colour(self):
        self.assertEqual(rm.brightness(OWN, 1, frame(a2=255, a4=255)), 0)
        self.assertEqual(rm.brightness(OWN, 1, frame(a2=255, a3=200, a4=90)), 90)

    def test_a_hazer_is_not_called_dark(self):
        self.assertIsNone(rm.brightness({"Fog": 1, "Fan": 2}, 1, frame(a1=255)))
        fixture = types.SimpleNamespace
        lights = {"H": fixture(channels={"Fog": 1}, address=1, universe=1), "P": fixture(channels=PAR, address=5, universe=2)}
        self.assertEqual(rm.light(lights, {1: frame(a1=9)}), {"P": 0})
        self.assertEqual(rm.light(lights, {1: None, 2: frame(a6=8)}), {"P": 8})

    def test_what_the_program_sends_in_blackout_is_judged_dark_and_a_leak_is_not(self):
        import fixture_pixels as fp
        for channels in (PAR, {**HEAD}, fp.complete({"Red": 1, "Green": 2, "Blue": 3, "White": 4})):
            for level, dark in ((0, True), (255, False)):
                values = fp.physical({n: 200 for n in channels}, level, channels)
                values["Dimmer"] = level
                data = bytearray(512)
                for name, offset in fp.real_channels(channels).items():
                    data[offset - 1] = values[name]
                self.assertEqual(rm.brightness(channels, 1, bytes(data)) == 0, dark)


class WriteErrorTests(unittest.TestCase):
    def test_only_the_unplugged_interface_while_unplugged_is_expected(self):
        plugged = [False]
        errors = rm.WriteErrors("U1", "USB device removed", lambda: not plugged[0])
        errors.add("U1", "USB device removed")
        for route, message in (("Network", "USB device removed"), ("U2", "USB device removed"), ("U1", "timed out")):
            errors.add(route, message)
        plugged[0] = True
        errors.add("U1", "USB device removed")
        self.assertEqual((errors.expected, len(errors.unexpected)), (1, 4))

    def test_it_hears_every_session_and_the_program_still_counts(self):
        from output_stats import FrameTiming
        errors = rm.WriteErrors("U1", "gone", lambda: True)
        stop = errors.listen(FrameTiming)
        try:
            sessions = [FrameTiming(.04) for _ in range(3)]
            for timing in sessions:
                timing.error("U1", "gone")
        finally:
            stop()
        sessions[0].error("U1", "gone")
        self.assertEqual((errors.expected, [t.summary()["write_errors"] for t in sessions]), (3, [2, 1, 1]))


class WitnessTests(unittest.TestCase):
    def record(self, *stretches):
        """Pairs for (seconds, brightness) stretches of frames every 40 ms; None: two failed writes."""
        at, numbers = 10.0, []
        for stretch in stretches:
            if stretch is None:
                numbers += [at, rm.UNPLUGGED, at + .01, rm.UNPLUGGED]
                at += 3.2
                continue
            length, value = stretch
            for _ in range(round(length / .04)):
                numbers += [at, value]
                at += .04
        return numbers

    def test_repeated_disconnections_are_found_and_are_not_late_frames(self):
        seen = ob.frame_figures(self.record((2, 50), None, (2.8, 0), (5, 80), None, (2.8, 0), (1, 9), None, (2.8, 0)), .04)
        self.assertEqual((seen["late"], seen["dropped"], seen["failed_writes"], len(seen["breaks"])), (0, 0, 6, 3))
        self.assertEqual([b["dark_s"] for b in seen["breaks"]], [6.0, 6.0, None])

    def test_a_late_frame_is_found(self):
        numbers = self.record((1, 5))
        numbers += [numbers[-2] + .121, 5]
        seen = ob.frame_figures(numbers, .04)
        self.assertEqual((seen["late"], seen["dropped"], seen["longest_ms"]), (1, 2, 121.0))

    def test_the_witness_changes_nothing_and_writes_everything_down(self):
        from verify_hardware_output import MockWidget
        widget, path = MockWidget("0000AAAA"), os.path.join(tempfile.mkdtemp(), "f.bin")
        lamp = types.SimpleNamespace(channels=PAR, address=1, universe=1)
        witness = rm.FrameWitness(widget, [lamp], path)
        packet = lambda v: bytes([0x7E, 6, 1, 2, 0, v]) + bytes(511) + b"\xe7"
        self.assertEqual(widget.write(packet(77)), len(packet(77)))
        widget.write(bytes([0x7E, 3, 2, 0, 0, 0, 0xE7]))
        widget.unplugged = True
        self.assertRaises(OSError, widget.write, packet(1))
        witness.flush()
        widget.unplugged = False
        widget.write(packet(0))
        witness.flush()
        numbers = array.array("d")
        with open(path, "rb") as handle:
            numbers.frombytes(handle.read())
        self.assertEqual(list(numbers[1::2]), [77.0, rm.UNPLUGGED, 0.0])


class ObserverTests(unittest.TestCase):
    def test_times_and_shares(self):
        self.assertEqual([ob.seconds(t) for t in ("0:01.50", "18:22.94", "1:00:00.00", "2-01:00:00")], [1.5, 1102.94, 3600.0, 176400])
        cores = os.cpu_count() or 1
        found = ob.busiest({1: (5.0, "mds_stores"), 2: (1.0, "old")}, {1: (5.0 + cores, "mds_stores"), 2: (cores, "reused"), 3: (99, "me")}, 10, {3})
        self.assertEqual(found, [("mds_stores", 10.0, "Spotlight file index"), ("reused", 10.0, "")])

    def test_a_wrong_figure_is_reported(self):
        numbers = WitnessTests().record((4, 50), None, (2.8, 0), (4, 50))
        seen = ob.frame_figures(numbers, .04)
        run = {"frame_interval_s": .04, "output_sessions": 2, "frames": seen["frames"], "dmx_late": 0, "dmx_dropped": 0, "dmx_max_interval_ms": 40.0,
               "injected_faults": [{"ok": True, "window_s": 6.0}], "write_errors_expected": 2, "started_at": 0, "ended_at": 200, "cpu_percent_mean": 15.0,
               "processors": 10, "process": 7, "samples": [{"others_percent": 5.0, "memory_mb": 250.0}] * 4}
        host = []
        for n in range(4):
            host += [{"time": n * 60 + 1, "pid": 7, "cpu_s": n * 9.0, "memory_mb": 251.0}, {"from": n * 60 + 1, "to": n * 60 + 59, "host_busy": 6, "busiest": [["mds", 3.0, ""]]}]
        self.assertTrue(all(row[4] for row in ob.compare(run, numbers, host)), ob.compare(run, numbers, host))
        for wrong in ({"frames": seen["frames"] - 50}, {"dmx_late": 1}, {"cpu_percent_mean": 25.0}, {"write_errors_expected": 3}, {"process": 8}, {"dmx_max_interval_ms": 60.0},
                      {"samples": [{"others_percent": 9.0, "memory_mb": 250.0}] * 4}, {"samples": [{"others_percent": 5.0, "memory_mb": 300.0}] * 4}, {"injected_faults": []}):
            with self.subTest(wrong=str(wrong)[:40]):
                self.assertFalse(all(row[4] for row in ob.compare({**run, **wrong}, numbers, host)))
        self.assertFalse(all(row[4] for row in ob.compare(run, numbers, [])))
        self.assertEqual(ob.busiest_of_run(host, 0, 200), [("mds", 3.0, "Spotlight file index")])


class RunTests(unittest.TestCase):
    def test_a_missing_record_never_counts_as_agreement(self):
        import contextlib
        import io
        import sys
        path = os.path.join(tempfile.mkdtemp(), "run.json")
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(ob.main(["run", path, "--every", "1", "--", sys.executable, "-c", "pass", path]), 1)
            self.assertEqual(ob.main(["run", path, "--every", "1", "--", sys.executable, "-c", "raise SystemExit(2)", path]), 2)
        self.assertIn("could not be compared", said.getvalue())


if __name__ == "__main__":
    unittest.main()
