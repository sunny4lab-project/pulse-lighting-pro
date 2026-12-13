from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    from installation_configuration import ConfigurationCancelled, configure_installation
except ImportError:  # No Tk on this Python; the dialog tests below are skipped.
    configure_installation = None
from installation_output import Installation
from safe_frame import scripted_review
from patch_engine import Fixture, Patch
from stage_renderer import physical_stage_values


class InstallationConfigurationTest(unittest.TestCase):
    def setUp(self):
        self.patch = Patch()
        self.fixture = Fixture("Front", 1, 17, 2, {"Dimmer": 1, "Pan": 2})
        self.patch.add(self.fixture)

    @unittest.skipIf(configure_installation is None, "tkinter is not available")
    def test_gui_configuration_passes_existing_safety_validator(self):
        answers = ["Maker", "Manual, two-channel mode", "Head",
                   "64,192", "Dimmer,Pan", "0,255", "Art-Net", "127.0.0.1"]
        with patch("installation_configuration.simpledialog.askstring", side_effect=answers), \
                patch("installation_configuration.review_safe_frame", scripted_review([0, 128])):
            config = configure_installation(None, self.patch)
        installation = Installation(self.patch, config)
        self.assertEqual(installation.plan.safe_frames()[1][16:18], bytes((0, 128)))
        self.assertEqual(installation.plan.encode({"Front": {"Dimmer": 40, "Pan": 142}})[1][16:18],
                         bytes((40, 142)))

    @unittest.skipIf(configure_installation is None, "tkinter is not available")
    def test_assigned_usb_interface_needs_no_typed_route(self):
        route = {"protocol": "ENTTEC", "port": "COM3", "case_serial": "01234567", "firmware": "2.4"}
        hardware = SimpleNamespace(routes=lambda: ({"1": route}, {}))
        answers = ["Maker", "Manual, two-channel mode", "Head", "64,192", "Dimmer,Pan", "0,255"]
        with patch("installation_configuration.simpledialog.askstring", side_effect=answers) as asked, \
                patch("installation_configuration.review_safe_frame", scripted_review([0, 128])):
            config = configure_installation(None, self.patch, hardware)
        self.assertEqual(asked.call_count, len(answers))
        self.assertEqual(config["routes"], {"1": route})
        Installation(self.patch, config)

    @unittest.skipIf(configure_installation is None, "tkinter is not available")
    def test_unplugged_assignment_stops_configuration(self):
        hardware = SimpleNamespace(routes=lambda: ({}, {1: "Assigned interface is not plugged in"}))
        answers = ["Maker", "Manual, two-channel mode", "Head", "64,192", "Dimmer,Pan", "0,255"]
        with patch("installation_configuration.simpledialog.askstring", side_effect=answers), \
                patch("installation_configuration.review_safe_frame", scripted_review([0, 128])):
            with self.assertRaisesRegex(ValueError, "not plugged in"):
                configure_installation(None, self.patch, hardware)

    @unittest.skipIf(configure_installation is None, "tkinter is not available")
    def test_cancelling_entry_leaves_patch_disarmed(self):
        with patch("installation_configuration.simpledialog.askstring", return_value=None):
            with self.assertRaises(ConfigurationCancelled):
                configure_installation(None, self.patch)
        self.assertTrue(self.patch.blackout)

    def test_visualizer_reads_the_host_frame_instead_of_programmer_values(self):
        data = bytes(16) + bytes((200, 140)) + bytes(494)
        session = SimpleNamespace(last_written_frames={1: data})
        app = SimpleNamespace(installation_session=session, patch=self.patch)
        self.assertEqual(physical_stage_values(app, [self.fixture]), {"Front": {"Dimmer": 200, "Pan": 140}})
        self.assertEqual(self.patch.levels["Front"]["Dimmer"], 0)
