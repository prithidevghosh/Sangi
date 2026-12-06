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
                    model="projects/fixture/locations/us-central1/publishers/google/models/gemini-live-2.5-flash-native-audio",
                    upstream="ws://localhost",
                    access_token=lambda: bool(configured),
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

    def test_device_can_repeatedly_restart_voice(self):
        with tempfile.TemporaryDirectory() as folder:
            app = create_app(
                devices={hashlib.sha256(b"tester").hexdigest(): "tester"},
                access_token=lambda: "fixture", db=Path(folder) / "state",
                upstream="ws://localhost", model="fixture",
            )
            headers = {"Authorization": "Bearer tester"}
            with TestClient(app) as client:
                for _ in range(50):
                    session = client.post("/v1/voice/sessions", headers=headers)
                    self.assertEqual(session.status_code, 201)
                    closed = client.delete("/v1/voice/sessions/" + session.json()["id"], headers=headers)
                    self.assertEqual(closed.status_code, 204)

    def test_stream_token_is_one_use_and_separate_from_device_credentials(self):
        from unittest.mock import patch
        from starlette.websockets import WebSocketDisconnect

        async def hold(session):
            await session.phone.send_json({"type": "ready"})
            await session.phone.receive_text()

        with (
            tempfile.TemporaryDirectory() as d,
            patch("backend.api.VoiceSession.run", hold),
        ):
            key = "device-example"
            app = create_app(
                devices={hashlib.sha256(key.encode()).hexdigest(): "owner"},
                model="projects/fixture/locations/us-central1/publishers/google/models/gemini-live-2.5-flash-native-audio",
                upstream="ws://localhost",
                access_token=lambda: "fixture",
                db=Path(d) / "state",
            )
            with TestClient(app) as client:
                auth = {"Authorization": "Bearer " + key}
                lease = client.post("/v1/voice/sessions", headers=auth).json()
                path = f"/v1/voice/sessions/{lease['id']}/stream"
                token = {"Authorization": "Bearer " + lease["stream_token"]}
                with (
                    self.assertRaises(WebSocketDisconnect),
                    client.websocket_connect(path, headers=auth),
                ):
                    pass
                with client.websocket_connect(path, headers=token) as stream:
                    self.assertEqual(stream.receive_json()["type"], "ready")
                    with (
                        self.assertRaises(WebSocketDisconnect),
                        client.websocket_connect(path, headers=token),
                    ):
                        pass
                    stream.send_text("finished")
                with (
                    self.assertRaises(WebSocketDisconnect),
                    client.websocket_connect(path, headers=token),
                ):
                    pass
                self.assertEqual(client.get("/v1/ride", headers=token).status_code, 401)
