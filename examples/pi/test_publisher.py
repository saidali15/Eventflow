import json
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

from publisher import publish


@contextmanager
def serve(handler):
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


class PublisherTest(unittest.TestCase):
    def test_sends_event_to_ingestion_endpoint(self):
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_POST(self):
                captured.update(
                    path=self.path,
                    authorization=self.headers["Authorization"],
                    environment=self.headers["X-EventFlow-Environment"],
                    body=json.loads(
                        self.rfile.read(int(self.headers["Content-Length"]))
                    ),
                )
                self.send_response(202)
                self.end_headers()
                self.wfile.write(b'{"status":"accepted","event_id":"test-event"}')

        event = {
            "event_type": "sensor.reading",
            "source": "raspberry-pi",
            "payload": {"value": 23},
        }
        with serve(Handler) as base:
            response = publish(base + "/api/v1", "test-key", event, "test-environment")
        self.assertEqual(response["event_id"], "test-event")
        self.assertEqual(
            captured,
            {
                "path": "/api/v1/events",
                "authorization": "Bearer test-key",
                "environment": "test-environment",
                "body": event,
            },
        )

    def test_requires_tls_for_remote_publishers(self):
        with self.assertRaisesRegex(ValueError, "requires HTTPS"):
            publish("http://api.example.invalid/api/v1", "test-key", {})
