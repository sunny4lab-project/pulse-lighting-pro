import json
from threading import Event
import unittest
from unittest.mock import Mock

from obs_input import ObsInput, identify_message, scene_event


class ObsTests(unittest.TestCase):
    def test_scene_messages_and_identification(self):
        hello = {"op": 0, "d": {"rpcVersion": 1, "authentication": {"salt": "salt", "challenge": "challenge"}}}
        response = identify_message(hello, "password")
        self.assertEqual(response["op"], 1)
        self.assertEqual(response["d"]["eventSubscriptions"], 4)
        self.assertEqual(len(response["d"]["authentication"]), 44)
        self.assertNotEqual(response, identify_message(hello, "different"))
        self.assertIsNone(scene_event({"op": 7, "d": {"eventType": "CurrentProgramSceneChanged"}}))

    def test_injected_connection_observes_scene_change_and_closes(self):
        barrier = Event()
        scene = {"op": 5, "d": {"eventType": "CurrentProgramSceneChanged", "eventData": {"sceneName": "Prayer"}}}
        messages = iter([{"op": 0, "d": {"rpcVersion": 1}}, {"op": 2, "d": {"negotiatedRpcVersion": 1}}, scene])

        def recv():
            message = next(messages, None)
            if message is None:
                barrier.set()
                raise EOFError()
            return json.dumps(message)

        connection = Mock()
        connection.recv.side_effect = recv
        adapter = ObsInput(lambda *args, **kwargs: connection)
        adapter.start(4455, "")
        self.assertTrue(barrier.wait(2))
        adapter.worker.join(2)
        self.assertEqual(adapter.consume()[1], "Prayer")
        self.assertEqual(json.loads(connection.send.call_args.args[0])["op"], 1)
        connection.close.assert_called_once()
        adapter.stop()
