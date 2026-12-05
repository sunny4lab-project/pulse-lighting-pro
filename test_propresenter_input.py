from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from threading import Thread
import unittest

from propresenter_input import read_slide


class PresenterTests(unittest.TestCase):
    def test_reads_documented_endpoint_over_loopback(self):
        class ServerHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path != "/v1/presentation/slide_index":
                    self.send_error(404)
                    return
                body = json.dumps(self.server.payload).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        with HTTPServer(("127.0.0.1", 0), ServerHandler) as server:
            server.payload = {"presentation_index": {"index": 3, "presentation_id": {"name": "Opening"}}}
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": .01})
            worker.start()
            try:
                self.assertEqual(read_slide(server.server_port), ("Opening", 3))
                server.payload = {"presentation_index": None}
                self.assertIsNone(read_slide(server.server_port))
                server.payload = {"other": {}}
                with self.assertRaises(KeyError):
                    read_slide(server.server_port)
            finally:
                server.shutdown()
                worker.join()
