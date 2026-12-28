"""One stuck interface never delays the others (output_lanes). Every interface is pretended; nothing leaves this computer."""
import threading
import time
import types
import unittest
import unittest.mock

import output_lanes
from installation_output import InstallationOutput
from output_transport import UsbOutput

HOME = bytes(512)
LIT = bytes([200]) + bytes(511)


class Port:
    """A USB port: quick, slow, gone, or hanging until ``free`` is set."""

    def __init__(self):
        self.slow = 0.0
        self.away = self.closing_hangs = False
        self.free = threading.Event()
        self.free.set()
        self.seen, self.closed = [], 0

    def write(self, data):
        if self.away:
            raise OSError("USB device removed")
        self.free.wait()
        if self.slow:
            time.sleep(self.slow)
        self.seen.append((time.perf_counter(), bytes(data[5:-1])))
        return len(data)

    def close(self):
        if self.closing_hangs:
            self.free.wait()
        self.closed += 1


class Lanes(unittest.TestCase):
    def output(self, count=3, **options):
        self.ports = {f"P{u}": Port() for u in range(1, count + 1)}
        self.opened = []

        def opener(route, universe, **_k):
            port = self.ports[route["port"]]
            if port.away:
                raise OSError("not there")
            self.opened.append(route["port"])
            return UsbOutput(port, universe), port
        patcher = unittest.mock.patch("hardware_drivers.EnttecUsbProDriver.open", opener)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.routes = {str(u): {"protocol": "ENTTEC", "port": f"P{u}"} for u in range(1, count + 1)}
        plan = types.SimpleNamespace(safe_frames=lambda: {u: HOME for u in range(1, count + 1)})
        out = InstallationOutput(types.SimpleNamespace(plan=plan, routes=self.routes), **{"watchdog": 5, "independent": True, **options})

        def end():
            for port in self.ports.values():
                port.free.set()
            out.close()
        self.addCleanup(end)
        return out

    def lit(self, out):
        out.arm(confirm_simulated=True)
        out.release_blackout(confirm_simulated=True)
        out.submit_frames({int(u): LIT for u in self.routes})

    def longest(self, name, since):
        times = [t for t, _f in self.ports[name].seen if t >= since]
        return max(b - a for a, b in zip(times, times[1:]))

    def until(self, what, seconds=3):
        end = time.perf_counter() + seconds
        while not what():
            self.assertLess(time.perf_counter(), end, "it did not happen in time")
            time.sleep(.005)

    def test_a_hanging_interface_does_not_delay_the_others(self):
        out = self.output()
        self.lit(out)
        time.sleep(.3)
        since = time.perf_counter()
        self.ports["P2"].free.clear()
        time.sleep(1.0)
        for name in ("P1", "P3"):
            self.assertLess(self.longest(name, since), .06, name)
            self.assertGreaterEqual(len([t for t, _f in self.ports[name].seen if t >= since]), 23)
        self.assertEqual([line.universes for line in out.lost_lines()], [(2,)])
        self.assertIn("did not answer", out.reports()[1]["why"])
        self.assertEqual(sorted(out.last_written_frames), [1, 3])
        self.assertIsNone(out.fault)

    def test_it_comes_back_dark_with_a_new_sender_and_the_old_one_counts_for_nothing(self):
        out = self.output()
        self.lit(out)
        time.sleep(.15)
        stuck = self.ports["P2"]
        stuck.free.clear()
        self.until(out.lost_lines)
        frames = out.reports()[1]["frames"]
        self.ports["P2"] = Port()                                   # plugged in again
        out.bring_back(out.lost_lines()[0], self.routes["2"])
        stuck.free.set()                                            # the old write ends only now
        time.sleep(.2)
        self.assertEqual({f for _t, f in self.ports["P2"].seen}, {HOME})
        self.assertEqual(out.last_written_frames[2], HOME)
        self.assertEqual(out.reports()[1]["state"], "Held dark")
        self.assertAlmostEqual(out.reports()[1]["frames"] - frames, len(self.ports["P2"].seen), delta=1)
        out.release_lines()
        time.sleep(.1)
        self.assertEqual(self.ports["P2"].seen[-1][1], LIT)
        self.assertEqual(self.ports["P1"].seen[-1][1], LIT)

    def test_a_port_that_does_not_even_close_is_not_opened_twice(self):
        out = self.output()
        self.lit(out)
        self.ports["P2"].closing_hangs = True
        self.ports["P2"].free.clear()
        self.until(out.lost_lines)
        self.assertRaises(OSError, out.bring_back, out.lost_lines()[0], self.routes["2"])
        self.assertEqual(self.opened.count("P2"), 1)
        self.assertTrue(out.lost_lines())

    def test_blackout_reaches_a_slow_interface_before_any_older_frame(self):
        out = self.output()
        self.lit(out)
        self.ports["P2"].slow = .12                                 # three frames long: slow, not hanging
        time.sleep(.6)
        self.assertFalse(out.lost_lines())
        out.blackout()
        at = time.perf_counter()
        time.sleep(.5)
        after = [f for t, f in self.ports["P2"].seen if t > at]
        self.assertLessEqual(after.count(LIT), 1)                   # at most the one that was on its way
        self.assertEqual(set(after[1:]), {HOME})
        for name in ("P1", "P3"):
            first = next(t for t, f in self.ports[name].seen if t > at - .001 and f == HOME)
            self.assertLess(first - at, .02, name)

    def test_a_slow_interface_is_counted_late_and_cannot_hide(self):
        out = self.output()
        self.lit(out)
        time.sleep(.4)
        self.assertEqual(out.timing.summary()["late"], 0)
        self.ports["P3"].slow = .1
        time.sleep(1)
        summary = out.timing.summary()
        self.assertGreater(summary["late"], 3)
        self.assertGreater(summary["max_interval_ms"], 90)
        self.assertEqual({n: line["late"] > 0 for n, line in summary["lines"].items()}, {"U1": False, "U2": False, "U3": True})

    def test_a_removed_interface_and_all_removed(self):
        out = self.output()
        self.lit(out)
        time.sleep(.1)
        self.ports["P1"].away = True
        self.until(out.lost_lines)
        time.sleep(.2)
        self.assertEqual([r["errors"] for r in out.reports()], [1, 0, 0])
        self.assertEqual(out.timing.summary()["write_errors"], 1)
        self.assertIsNone(out.fault)
        for port in self.ports.values():
            port.away = True
        self.until(lambda: out.fault)
        self.assertIn("USB device removed", out.fault)

    def test_the_end_is_dark_everywhere_and_does_not_wait_for_a_hanging_one(self):
        out = self.output()
        self.lit(out)
        time.sleep(.1)
        out.blackout()
        out.close()
        for name, port in self.ports.items():
            self.assertEqual((port.seen[-1][1], port.closed), (HOME, 1), name)
        out = self.output()
        self.lit(out)
        time.sleep(.1)
        self.ports["P2"].closing_hangs = True
        self.ports["P2"].free.clear()
        began = time.perf_counter()
        with self.assertRaises(OSError):                            # said, not hidden
            out.close()
        self.assertLess(time.perf_counter() - began, 2)
        for name in ("P1", "P3"):
            self.assertEqual((self.ports[name].seen[-1][1], self.ports[name].closed), (HOME, 1), name)

    def test_a_console_that_stops_giving_values_ends_dark(self):
        out = self.output(watchdog=.2)
        self.lit(out)
        self.until(lambda: out.fault)
        self.assertIn("heartbeat", out.fault)
        out._thread.join(1)                                         # the fault is noted first, the dark frame goes out right after it
        self.assertFalse(out._thread.is_alive())
        for port in self.ports.values():
            self.assertEqual(port.seen[-1][1], HOME)

    def test_with_one_way_out_or_the_old_rule_nothing_changes(self):
        for options in ({"count": 1}, {"independent": False}):
            out = self.output(**options)
            before = threading.active_count()
            self.lit(out)
            self.assertEqual((out.lanes, threading.active_count() - before), ([], 1))
            time.sleep(.1)
            self.assertEqual(self.ports["P1"].seen[-1][1], LIT)

    def test_network_lines_of_one_interface_share_a_sender(self):
        from network_lines import NetworkLine

        def line(via=None):
            writer = None if via is None else NetworkLine.__new__(NetworkLine)
            if writer is not None:
                writer.via = via
            return types.SimpleNamespace(writer=writer)
        lost = types.SimpleNamespace(writer=None, away=({"protocol": "sACN", "host": "10.0.0.5", "via": "en5"}, [9], None))
        a, b, c, d, e = line(), line(), line("en5"), line("en5"), line("")
        self.assertEqual(output_lanes.groups([a, b, c, d, e, lost]), [[a], [b], [c, d, lost], [e]])


if __name__ == "__main__":
    unittest.main()
