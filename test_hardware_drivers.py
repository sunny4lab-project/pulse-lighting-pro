import unittest
from unittest.mock import Mock, patch

from enttec_rdm import widget_packet
from hardware_drivers import USB_DRIVERS
from output_transport import enttec_packet


class DmxkingDriverTest(unittest.TestCase):
    def setUp(self):
        self.driver = USB_DRIVERS["DMXking ultraDMX Micro"]
        self.route = {"port": "COM7", "case_serial": "12345678", "firmware": "1.44"}
        self.port = Mock()
        self.port.write.side_effect = len

    def responses(self, model):
        replies = (
            widget_packet(77, b"\x6b\x6aDMXking"), widget_packet(78, bytes((model, 0))),
            widget_packet(3, bytes((44, 1, 9, 1, 40))), widget_packet(10, bytes.fromhex("78563412")),
        )
        self.port.read.side_effect = [part for reply in replies for part in (reply[:4], reply[4:])]

    def test_identity_and_physical_packet_writer(self):
        self.responses(3)
        with patch("hardware_drivers._open_serial", return_value=self.port) as opened:
            writer, handle = self.driver.open(self.route, 2)
        opened.assert_called_once_with("COM7")
        self.assertIs(handle, self.port)
        frame = bytes([200]) + bytes(511)
        writer.send({2: frame})
        self.port.write.assert_called_with(enttec_packet(frame))

    def test_rejects_different_model_before_dmx_output(self):
        self.responses(2)
        with patch("hardware_drivers._open_serial", return_value=self.port):
            with self.assertRaisesRegex(ValueError, "ultraDMX Micro"):
                self.driver.open(self.route, 2)
        self.port.close.assert_called_once()
        self.assertEqual([call.args[0][1] for call in self.port.write.call_args_list], [77, 78])
