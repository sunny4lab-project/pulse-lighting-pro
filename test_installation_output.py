import socket
from types import SimpleNamespace
import unittest

from installation_output import Installation, InstallationOutput
from patch_engine import Fixture, Patch


class InstallationTests(unittest.TestCase):
    def setUp(self):
        import mock_ports
        mock_ports.hold(self)
        self.patch=Patch()
        records=[]
        for name,u in (("One",1),("Two",2)):
            channels={"Dimmer":1,"Reset":2}
            self.patch.add(Fixture(name,u,1,2,channels,"Stage"))
            records.append({"entry":{"name":name,"universe":u,"address":1,"group":"Stage",
                            "profile":{"model":"Mock head","manufacturer":"Bench fixture","footprint":2,
                                       "channels":channels},
                            "safe_slots":[0,12],"movement_limits":{},"channel_limits":{}},
                            "chart":"test chart","ranges":{"Dimmer":[0,255]}})
        self.config={"fixtures":records,"routes":{"1":{"protocol":"Art-Net","host":"127.0.0.1"},
                                          "2":{"protocol":"sACN","host":"127.0.0.1"}}}

    def test_continuous_actual_udp_routes_safe_then_shared_levels(self):
        plan=Installation(self.patch,self.config)
        self.patch.blackout=False
        self.patch.set_level(["Two"],"Dimmer",120)
        self.patch.set_level(["Two"],"Reset",255)
        app=SimpleNamespace(patch=self.patch,cues={(1,0):{"One":{"Dimmer":200}}},
                            faders={(1,0):50},flashes=set(),group_masters={},master=SimpleNamespace(get=lambda:50))
        with (socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as artnet,
              socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sacn):
            for receiver,port in ((artnet,6454),(sacn,5568)):
                receiver.bind(("127.0.0.1",port))
                receiver.settimeout(1)
            output=InstallationOutput(plan)
            output.arm(confirm_simulated=True)
            try:
                self.assertEqual(artnet.recv(1024)[-512:-510],bytes([0,12]))
                self.assertEqual(sacn.recv(1024)[-512:-510],bytes([0,12]))
                output.release_blackout(confirm_simulated=True)
                output.submit(plan.snapshot(app))
                for receiver,value in ((artnet,50),(sacn,60)):
                    for _ in range(6):
                        if receiver.recv(1024)[-512:-510]==bytes([value,12]):
                            break
                    else:
                        self.fail("No reviewed live frame received")
            finally:
                output.close()

    def test_frozen_console_falls_back_to_the_safe_frame_without_the_gui(self):
        """A GUI freeze stops submissions (Esc cannot run): the output worker's 0.5 s watchdog sends
        the safe frame by itself and stops. Loopback (UDP to this machine), not physical."""
        import time
        plan=Installation(self.patch,self.config)
        self.patch.blackout=False
        app=SimpleNamespace(patch=self.patch,cues={(1,0):{"One":{"Dimmer":200}}},
                            faders={(1,0):50},flashes=set(),group_masters={},master=SimpleNamespace(get=lambda:100))
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as artnet:
            artnet.bind(("127.0.0.1",6454))
            artnet.settimeout(1)
            output=InstallationOutput(plan)
            output.arm(confirm_simulated=True)
            try:
                output.release_blackout(confirm_simulated=True)
                output.submit(plan.snapshot(app))
                for _ in range(10):
                    if artnet.recv(1024)[-512]>0:
                        break
                else:
                    self.fail("No live level received")
                frozen=time.monotonic()                       # no more submissions from here on
                last=None
                while time.monotonic()-frozen<2:
                    try:
                        last=artnet.recv(1024)[-512:-510]
                    except socket.timeout:
                        break
                    if last==bytes([0,12]) and output.fault:
                        break
                self.assertEqual(last,bytes([0,12]))          # dimmer 0, reset slot at its safe value
                self.assertIn("heartbeat",output.fault)
                self.assertLess(time.monotonic()-frozen,1.5)
            finally:
                output.close()

    def test_unreviewed_routes_and_service_ranges_are_rejected(self):
        self.config["fixtures"][0]["ranges"]["Reset"]=[0,255]
        with self.assertRaisesRegex(ValueError,"protected"):
            Installation(self.patch,self.config)
        del self.config["fixtures"][0]["ranges"]["Reset"]
        self.config["routes"].pop("2")
        with self.assertRaisesRegex(ValueError,"one output route"):
            Installation(self.patch,self.config)
