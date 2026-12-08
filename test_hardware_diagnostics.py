import unittest
from unittest.mock import Mock, patch

from output_transport import UsbOutput


class HardwareDiagnosticsTests(unittest.TestCase):
    def test_only_full_successful_writes_update_host_statistics(self):
        port=Mock()
        port.write.side_effect=lambda packet:len(packet)
        output=UsbOutput(port,3)
        self.assertIsNone(output.diagnostics()["last_slots"])
        slots=bytes([0,25])+bytes(510)
        with patch("output_transport.monotonic",side_effect=(1.0,1.04)):
            output.send({3:slots})
            output.send({3:slots})
        values=output.diagnostics()
        self.assertEqual(values["packets_written"],2)
        self.assertEqual(values["last_slots"][1],25)
        self.assertEqual(values["host_write_hz"],25)
        port.write.side_effect=None
        port.write.return_value=0
        with self.assertRaisesRegex(OSError,"Incomplete"):
            output.send({3:bytes(512)})
        after=output.diagnostics()
        self.assertEqual((after["packets_written"],after["write_errors"]),(2,1))
        self.assertEqual(after["last_slots"][1],25)
        self.assertIn("Incomplete",after["last_error"])
