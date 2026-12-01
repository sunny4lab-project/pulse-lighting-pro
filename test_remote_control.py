import unittest

from integration_core import CommandQueue
from remote_control import PreviewRemote, RemoteState


class RemoteTests(unittest.TestCase):
    def test_pairing_roles_revocation_and_expiry(self):
        time = [0]
        commands = CommandQueue()
        state = RemoteState(commands, lambda: time[0])
        code = state.invite("Operator")
        self.assertIsNone(state.pair("incorrect"))
        token, actions = state.pair(code)
        auth = "Bearer " + token
        self.assertIsNone(state.pair(code))
        self.assertEqual(state.active_count(), 1)
        self.assertNotIn("blackout", actions)
        with self.assertRaises(PermissionError):
            state.submit(auth, "blackout", {})
        state.submit(auth, "intensity", {"fixture": "Head", "value": 200})
        self.assertEqual(list(commands.drain()), [("intensity", {"fixture": "Head", "value": 200})])
        state.revoke()
        self.assertEqual(state.active_count(), 0)
        with self.assertRaises(PermissionError):
            state.submit(auth, "cue", {})
        code = state.invite("Viewer")
        time[0] = 121
        self.assertIsNone(state.pair(code))

    def test_preview_state_defaults_to_disarmed_and_bounded(self):
        remote = PreviewRemote(CommandQueue())
        self.assertIsNone(remote.server)
        self.assertTrue(remote.state.snapshot()["blackout"])
        remote.state.update(False, {f"Fixture {i}": None for i in range(1024)})
        self.assertEqual(len(remote.state.snapshot()["fixtures"]), 128)
        self.assertEqual(remote.state.snapshot()["fixture_count"], 1024)
        with self.assertRaises(ValueError):
            remote.start("0.0.0.0", 0, "", "")
