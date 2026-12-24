import time
import unittest
from dataclasses import replace
from threading import Event
from unittest.mock import patch

from production_preview import OutputPlan, PatchEntry, SimulatedOutput
from production_enttec import EnttecCapture, ProductionEnttecOutput


PROFILE={"model":"Synthetic acceptance head","footprint":5,
         "channels":{"Dimmer":1,"Pan":2,"PanFine":3,"Shutter":4,"Strobe":5}}
ENTRY=PatchEntry("Left",1,5,"Front",PROFILE,(0,0x20,42,18,5),
                 {"Pan":(0x2000,0xa000)},{"Shutter":(18,24),"Strobe":(5,5)})


class ProductionPreviewTests(unittest.TestCase):
    def test_enttec_routes_fail_closed_and_safe_fanout_after_short_write(self):
        plan=OutputPlan([ENTRY,replace(ENTRY,name="Right",universe=2)])
        a,b=EnttecCapture(),EnttecCapture()
        with self.assertRaises(PermissionError):
            ProductionEnttecOutput(plan,{1:a,2:b})
        with self.assertRaises(PermissionError):
            ProductionEnttecOutput(plan,{1:a,2:object()},mock=True)
        with self.assertRaises(ValueError):
            ProductionEnttecOutput(plan,{1:a,2:a},mock=True)
        output=ProductionEnttecOutput(plan,{1:a,2:b},mock=True,refresh_hz=40)
        output.arm(confirm_simulated=True)
        try:
            deadline=time.monotonic()+1
            while b.last_packet is None and time.monotonic()<deadline:
                time.sleep(.005)
            self.assertIsNotNone(b.last_packet)
            self.assertEqual(b.last_packet[9:14],bytes(ENTRY.safe_slots))
            output.release_blackout(confirm_simulated=True)
            output.submit({"Right":{"Dimmer":153,"Pan":0x3456}})
            while b.last_packet[9]!=153 and time.monotonic()<deadline:
                time.sleep(.005)
            self.assertEqual(b.last_packet[9:14],bytes((153,0x34,0x56,18,5)))
            a.short_write=True
            while not output.fault and time.monotonic()<deadline:
                time.sleep(.005)
            self.assertIn("Incomplete USB write",output.fault or "")
        finally:
            output.close()
        self.assertEqual(b.last_packet[9:14],bytes(ENTRY.safe_slots))
        self.assertGreaterEqual(output.diagnostics()["routes"][1]["write_errors"],1)
        with self.assertRaises(RuntimeError):
            output.arm(confirm_simulated=True)

    def test_verified_limits_safe_bytes_and_two_universes(self):
        plan=OutputPlan([ENTRY,replace(ENTRY,name="Right",universe=2,group="Rear")])
        self.assertEqual(plan.safe_frames()[1][4:9],bytes(ENTRY.safe_slots))
        frames=plan.encode({"Left":{"Pan":0x3456,"Dimmer":180,"Shutter":22},
                            "Right":{"Dimmer":77}},{"Front":50})
        self.assertEqual(frames[1][4:9],bytes((90,0x34,0x56,22,5)))
        self.assertEqual(frames[2][4],77)
        for values in ({"PanFine":255},{"Pan":0},{"Shutter":255},{"Strobe":6}):
            with self.assertRaises(ValueError):
                plan.encode({"Left":values})
        with self.assertRaisesRegex(ValueError,"overlap"):
            OutputPlan([ENTRY,replace(ENTRY,name="Overlap",address=7)])
        with self.assertRaisesRegex(ValueError,"every slot"):
            OutputPlan([replace(ENTRY,safe_slots=())])
        with self.assertRaisesRegex(ValueError,"allowed range"):
            OutputPlan([replace(ENTRY,channel_limits={})])

    def test_worker_blackout_watchdog_and_explicit_rearm(self):
        plan=OutputPlan([ENTRY])
        clock=[0.0]
        session=SimulatedOutput(plan,refresh_hz=40,watchdog=.15,clock=lambda:clock[0])
        packets=[]
        received=Event()
        received_active=Event()
        emit=session._emit
        def capture(frames):
            emit(frames)
            packets.append(session.usb_packets[1])
            received.set()
            if packets[-1][9]==100:
                received_active.set()
        with patch.object(session,"_emit",side_effect=capture):
            with self.assertRaises(RuntimeError):
                session.arm()
            session.arm(confirm_simulated=True)
            try:
                self.assertTrue(received.wait(1))
                self.assertEqual(packets[0][9:14],bytes(ENTRY.safe_slots))
                session.blackout()
                session.submit({"Left":{"Dimmer":100}})
                with self.assertRaises(RuntimeError):
                    session.release_blackout()
                session.release_blackout(confirm_simulated=True)
                session.submit({"Left":{"Dimmer":100}})
                self.assertTrue(received_active.wait(2))
                clock[0]=1.0
                deadline=time.monotonic()+1
                while not session.fault and time.monotonic()<deadline:
                    time.sleep(.01)
                self.assertIn("heartbeat",session.fault or "")
            finally:
                session.close()
        self.assertTrue(any(packet[9]==100 for packet in packets))
        self.assertEqual(packets[-1][9:14],bytes(ENTRY.safe_slots))
        self.assertEqual(session.receivers.frames["Art-Net",1],plan.safe_frames()[1])
        self.assertEqual(session.receivers.frames["sACN",1],plan.safe_frames()[1])
        with self.assertRaises(RuntimeError):
            session.arm(confirm_simulated=True)

    def test_communications_fault_attempts_fixture_safe_state(self):
        session=SimulatedOutput(OutputPlan([ENTRY]))
        safe_emitted=Event()
        def fail_then_recover(frames):
            if not session.fault:
                raise OSError("mock unplug")
            self.assertEqual(frames,session.plan.safe_frames())
            safe_emitted.set()
        with patch.object(session,"_emit",side_effect=fail_then_recover):
            session.arm(confirm_simulated=True)
            try:
                self.assertTrue(safe_emitted.wait(1))
                self.assertEqual(session.fault,"mock unplug")
            finally:
                session.close()


class BlackoutKeepsTheScheduleTests(unittest.TestCase):
    def test_a_blackout_frame_does_not_make_the_next_frame_late(self):
        """Blackout sends the safe frame at once; the regular frame after it stays on schedule
        (before the fix each blackout left a ~75 ms gap, counted as one late frame). With the timers and priority the
        console switches on for output (settle_memory): without them a busy or virtual computer rounds every wait up."""
        import output_scheduling
        output_scheduling.begin_output()
        self.addCleanup(output_scheduling.end_output)
        session=SimulatedOutput(OutputPlan([ENTRY]),refresh_hz=25,watchdog=2)
        gaps=[]
        last=[None]
        original=session.timing.record
        def record(now=None,routes=()):
            stamp=time.perf_counter()
            if last[0] is not None:
                gaps.append(stamp-last[0])
            last[0]=stamp
            original(now,routes)
        session.timing.record=record
        session.arm(confirm_simulated=True)
        try:
            for _ in range(6):
                time.sleep(.05)
                with session._lock:
                    session._last=time.monotonic(),session._last[1]     # keep the heartbeat fresh
                session.blackout()
            time.sleep(.2)
        finally:
            session.close()
        # On a failure, say how this computer wakes a bare timer with none of the console's code running.
        bare=[]
        for _ in range(20):
            before=time.perf_counter()
            Event().wait(.04)
            bare.append(round((time.perf_counter()-before)*1000))
        report=f"gaps {[round(gap*1000) for gap in gaps]} ms; a bare 40 ms wait here takes {sorted(bare)} ms"
        self.assertEqual(session.timing.late,0,report)
        self.assertLess(max(gaps),.06,report)
