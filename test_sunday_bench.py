from threading import Event
import unittest
from unittest.mock import Mock

from bench_output import BenchSession
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture


class SundayBenchTests(unittest.TestCase):
    def test_blackout_precedes_restore_after_in_flight_write(self):
        patch=EnterprisePatch()
        patch.add(Fixture("Dimmer",7,37,1,{"Dimmer":1}))
        patch.set_level(["Dimmer"],"Dimmer",175)
        port=Mock()
        entered,resume,restored=Event(),Event(),Event()
        levels=[]

        def write(packet):
            payload=bytes(packet[5:-1])
            self.assertEqual(len(payload),512)
            self.assertFalse(any(payload[:36]+payload[37:]))
            levels.append(payload[36])
            if payload[36] and not entered.is_set():
                entered.set()
                resume.wait(1)
            elif payload[36] and 0 in levels[2:]:
                restored.set()
            return len(packet)

        port.write.side_effect=write
        session=BenchSession(patch,port,7)
        session.start(bench_confirmed=True)
        try:
            patch.blackout=False
            session.submit(patch,100)
            self.assertTrue(entered.wait(.4))
            session.blackout()
            session.submit(patch,100)
            resume.set()
            self.assertTrue(restored.wait(.4))
            first=levels.index(175)
            self.assertEqual(levels[first+1:first+3],[0,175])
        finally:
            resume.set()
            session.close()
        self.assertEqual(levels[-1],0)

    def test_bench_rejects_moving_head_patch(self):
        patch=EnterprisePatch()
        patch.add(Fixture("Head",1,1,2,{"Dimmer":1,"Pan":2}))
        with self.assertRaisesRegex(ValueError,"single-channel"):
            BenchSession(patch,Mock(),1)
