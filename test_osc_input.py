import socket
import struct
import time
import unittest

from integration_core import CommandQueue
from osc_input import OscInput, decode_command


def osc_string(value):
    raw = value.encode() + b"\0"
    return raw + b"\0" * (-len(raw) % 4)


class OscTests(unittest.TestCase):
    def test_loopback_command_and_validation(self):
        queue = CommandQueue()
        listener = OscInput(queue)
        self.assertIsNone(listener.socket)
        port = listener.start(0)
        try:
            self.assertEqual(listener.socket.getsockname()[0], "127.0.0.1")
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
                command = osc_string("/pulse/cue") + osc_string(",ii") + struct.pack(">ii", 2, 10)
                sender.sendto(command, ("127.0.0.1", port))
                invalid = osc_string("/pulse/master") + osc_string(",i") + struct.pack(">i", 105)
                sender.sendto(invalid, ("127.0.0.1", port))
                deadline = time.monotonic() + 2
                while listener.accepted + listener.rejected < 2 and time.monotonic() < deadline:
                    listener.poll()
                    if listener.accepted + listener.rejected < 2:
                        time.sleep(.01)
            self.assertEqual(list(queue.drain()), [("cue", {"bank": 2, "slot": 9})])
            self.assertEqual((listener.accepted, listener.rejected), (1, 1))
        finally:
            listener.stop()

    def test_rejects_unterminated_and_unknown_packets(self):
        for packet in (b"A" * 12, osc_string("/pulse/arm") + osc_string(",")):
            with self.assertRaises(ValueError):
                decode_command(packet)

    def test_companion_path_only_actions(self):
        self.assertEqual(decode_command(osc_string("/pulse/cue/3/10")+osc_string(",")),
                         ("cue", {"bank":3,"slot":9}))
        self.assertEqual(decode_command(osc_string("/pulse/master/75")+osc_string(",")),
                         ("master", {"value":75}))
