import unittest
from threading import Event
from unittest.mock import Mock
from bench_output import BenchSession
from enterprise_pool import EnterprisePatch
from output_controller import OutputController
from patch_engine import Fixture

class Transport:
    def __init__(self): self.frames=[]
    def send(self,frames): self.frames.append(frames)

class ControllerTests(unittest.TestCase):
    def test_bench_watchdog_transmits_zero_without_gui_callback(self):
        patch=EnterprisePatch()
        patch.add(Fixture("Bench",1,1,1,{"Dimmer":1}))
        patch.blackout=False
        patch.set_level(["Bench"],"Dimmer",180)
        sent_level, sent_shutdown=Event(),Event()
        def write(packet):
            if packet[5]==90:
                sent_level.set()
            elif packet[5]==0 and sent_level.is_set():
                sent_shutdown.set()
            return len(packet)
        port=Mock()
        port.write.side_effect=write
        session=BenchSession(patch,port,1)
        session.INTERVAL=.01
        session.HEARTBEAT_TIMEOUT=.1
        session.start(bench_confirmed=True)
        try:
            session.submit(patch,50)
            self.assertTrue(sent_level.wait(2))
            self.assertTrue(sent_shutdown.wait(2))
            with self.assertRaisesRegex(RuntimeError,"Preview heartbeat expired"):
                session.submit(patch,50)
        finally:
            session.close()
        self.assertFalse(session.controller.armed)
        port.close.assert_called_once_with()

    def test_bench_close_reports_short_shutdown_write_and_closes_port(self):
        patch=EnterprisePatch()
        patch.add(Fixture("Bench",1,1,1,{"Dimmer":1}))
        port=Mock()
        port.write.return_value=5
        session=BenchSession(patch,port,1)
        session.controller.arm(bench_confirmed=True)
        with self.assertRaisesRegex(OSError,"USB shutdown frame failed: Incomplete USB write"):
            session.close()
        port.close.assert_called_once_with()
        self.assertFalse(session.controller.armed)
        with self.assertRaises(RuntimeError):
            session.controller.arm(bench_confirmed=True)

    def test_session(self):
        t=Transport()
        now=[0]
        c=OutputController(t,[1],lambda:now[0])
        self.assertFalse(c.send({1:bytes(512)}))
        self.assertEqual(t.frames,[])
        with self.assertRaises(RuntimeError): c.arm()
        c.arm(bench_confirmed=True)
        self.assertTrue(c.send({1:bytes([1])*512}))
        now[0]=1
        self.assertFalse(c.check_timeout())
        self.assertEqual(t.frames[-1],{1:bytes(512)})
        with self.assertRaises(RuntimeError): c.arm(bench_confirmed=True)
    def test_bad_frame(self):
        t=Transport()
        c=OutputController(t,[1])
        c.arm(bench_confirmed=True)
        with self.assertRaises(ValueError): c.send({2:bytes(512)})
        self.assertFalse(c.armed)
        self.assertIsNotNone(c.fault)
