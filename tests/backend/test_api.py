import hashlib
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from backend.api import create_app


class ApiTest(unittest.TestCase):
    def test_auth_session_and_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            configured = []
            c = TestClient(
                create_app(
                    devices={hashlib.sha256(b"local").hexdigest(): "d"},
                    read_key=lambda: bool(configured),
                    db=Path(d) / "state",
                )
            )
            h = {"Authorization": "Bearer local"}
            self.assertEqual(c.post("/v1/voice/sessions").status_code, 401)
            self.assertEqual(c.post("/v1/voice/sessions", headers=h).status_code, 503)
            configured.append(True)
            r = c.post("/v1/voice/sessions", headers=h)
            self.assertEqual(r.status_code, 201)
            self.assertEqual(c.post("/v1/voice/sessions", headers=h).status_code, 409)
            self.assertEqual(
                c.delete("/v1/voice/sessions/" + r.json()["id"], headers=h).status_code,
                204,
            )
            self.assertIsNone(c.get("/v1/ride", headers=h).json()["pending_operation"])
