import sys
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from audio_input import AudioInput


class AudioRoutingTests(TestCase):
    def test_selected_input_channel_uses_device_sample_rate(self):
        backend=Mock()
        backend.query_devices.return_value={"max_input_channels":4,"default_samplerate":44100}
        device=AudioInput()
        with patch.dict(sys.modules,{"sounddevice":backend}):
            with self.assertRaises(ValueError):
                device.start(2,5)
            device.start(2,3)
            options=backend.InputStream.call_args.kwargs
            self.assertEqual((options["device"],options["channels"],options["samplerate"]),(2,3,44100))
            samples=MagicMock()
            options["callback"](samples,1024,None,None)
            samples.__getitem__.assert_called_once_with((slice(None),2))
            device.stop()
        backend.InputStream.return_value.close.assert_called_once()
