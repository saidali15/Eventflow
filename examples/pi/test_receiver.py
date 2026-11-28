import hashlib
import hmac
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from receiver import accept, initialize


class SignedInboxTest(unittest.TestCase):
    def test_accepts_valid_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "inbox.sqlite3"
            initialize(path)
            secret, now, delivery = "a" * 64, 1000, str(uuid4())
            body = b'{"type":"sensor.reading","payload":{"value":23}}'
            signature = (
                "v1="
                + hmac.new(
                    secret.encode(),
                    f"{now}.{delivery}.".encode() + body,
                    hashlib.sha256,
                ).hexdigest()
            )
            self.assertEqual(
                accept(path, secret, delivery, str(now), signature, body, now), 204
            )
            self.assertEqual(
                accept(path, secret, delivery, str(now), signature, body, now), 204
            )
            self.assertEqual(
                accept(path, secret, delivery, str(now), signature, body + b" ", now),
                401,
            )
            self.assertEqual(
                accept(path, secret, delivery, str(now), signature, body, now + 301),
                401,
            )
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM inbox").fetchone()[0], 1
                )


if __name__ == "__main__":
    unittest.main()
