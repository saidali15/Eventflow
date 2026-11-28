"""A small signed-webhook receiver with a persistent SQLite inbox."""

import hashlib
import hmac
import json
import os
import re
import sqlite3
import sys
import time
from configparser import ConfigParser, Error as ConfigError
from contextlib import closing
from getpass import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import UUID

MAX_BODY_BYTES = 2 * 1024 * 1024
SIGNATURE = re.compile(r"v1=[0-9a-f]{64}", re.ASCII)


def initialize(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS inbox (
            delivery_id TEXT PRIMARY KEY,
            received_at INTEGER NOT NULL,
            event TEXT NOT NULL
        )""")


def accept(
    path, secret, delivery_id, timestamp, supplied_signature, body, now, test_reply=None
):
    if not timestamp.isascii() or not timestamp.isdecimal() or len(timestamp) > 12:
        return 401
    if abs(now - int(timestamp)) > 300 or not SIGNATURE.fullmatch(supplied_signature):
        return 401
    expected = (
        "v1="
        + hmac.new(
            secret.encode(),
            f"{timestamp}.{delivery_id}.".encode() + body,
            hashlib.sha256,
        ).hexdigest()
    )
    if not hmac.compare_digest(expected, supplied_signature):
        return 401
    try:
        valid_id = str(UUID(delivery_id))
        event = json.loads(body)
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            return 422
    except (ValueError, UnicodeError, RecursionError):
        return 422
    if test_reply is not None:
        return test_reply
    try:
        with closing(sqlite3.connect(path, timeout=3)) as db, db:
            db.execute(
                "INSERT INTO inbox VALUES (?, ?, ?) ON CONFLICT(delivery_id) DO NOTHING",
                (valid_id, now, json.dumps(event)),
            )
    except sqlite3.Error:
        return 503
    return 204


class Receiver(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def reply(self, status):
        if self.command == "POST" and self.path == "/webhooks/eventflow":
            print(f"Webhook response: HTTP {status}", flush=True)
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.reply(204 if self.path == "/health/live" else 404)

    def do_POST(self):
        if self.path != "/webhooks/eventflow":
            self.reply(404)
            return
        size = self.headers.get("Content-Length", "")
        if (
            self.headers.get("Transfer-Encoding") is not None
            or len(self.headers.get_all("Content-Length", [])) != 1
            or not size.isascii()
            or not size.isdecimal()
            or len(size) > 10
        ):
            self.reply(400)
            return
        length = int(size)
        if not 0 < length <= MAX_BODY_BYTES:
            self.reply(413)
            return
        try:
            body = self.rfile.read(length)
        except TimeoutError:
            self.reply(408)
            return
        if len(body) != length:
            self.reply(400)
            return
        self.reply(
            accept(
                self.server.inbox,
                self.server.secret,
                self.headers.get("X-EventFlow-Delivery", ""),
                self.headers.get("X-EventFlow-Timestamp", ""),
                self.headers.get("X-EventFlow-Signature", ""),
                body,
                int(time.time()),
                self.server.test_reply,
            )
        )


def main():
    folder = Path(__file__).resolve().parent
    config = ConfigParser(interpolation=None)
    try:
        config.read(folder / "settings.ini", encoding="utf-8-sig")
        secret = os.getenv("EVENTFLOW_RECEIVER_SECRET") or config.get(
            "receiver", "signing_secret", fallback=""
        )
        if not secret and sys.stdin.isatty():
            secret = getpass("Endpoint signing secret (input hidden): ").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", secret):
            raise ValueError(
                "Paste the endpoint signing secret under [receiver] in settings.ini."
            )
        port = int(
            os.getenv("EVENTFLOW_RECEIVER_PORT")
            or config.get("receiver", "port", fallback="8081")
        )
        if not 1 <= port <= 65535:
            raise ValueError("Receiver port must be between 1 and 65535.")
        path = folder / Path(
            os.getenv("EVENTFLOW_INBOX")
            or config.get("receiver", "database", fallback="eventflow-inbox.sqlite3")
        )
    except (ConfigError, ValueError) as exc:
        raise SystemExit(f"Receiver configuration: {exc}") from None
    reply = os.getenv("EVENTFLOW_TEST_REPLY", "")
    if reply not in {"", "503", "422"}:
        raise SystemExit("EVENTFLOW_TEST_REPLY must be empty, 503 or 422.")
    initialize(path)
    with HTTPServer(("127.0.0.1", port), Receiver) as server:
        server.inbox = path
        server.secret = secret
        server.test_reply = int(reply) if reply else None
        print(
            f"Receiver listening at http://127.0.0.1:{port}/webhooks/eventflow",
            flush=True,
        )
        print("Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nReceiver stopped.", flush=True)


if __name__ == "__main__":
    main()
