import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

from websockets.asyncio.server import serve

from backend.vertex import VertexLive
from backend.voice import VoiceSession


class VertexTest(unittest.IsolatedAsyncioTestCase):
    async def test_adc_and_live_handshake(self):
        vertex = VertexLive("fixture-project")
        self.assertEqual(
            vertex.endpoint,
            "wss://us-central1-aiplatform.googleapis.com/ws/"
            "google.cloud.aiplatform.v1.LlmBidiService/BidiGenerateContent",
        )
        credentials = Mock(valid=False, token="fixture-token")
        with patch(
            "backend.vertex.google.auth.default", return_value=(credentials, None)
        ) as adc:
            token = vertex.access_token()
            credentials.valid = True
            self.assertEqual(vertex.access_token(), token)
            adc.assert_called_once_with(
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
                quota_project_id="fixture-project",
            )
            credentials.refresh.assert_called_once()

        frames = []

        async def upstream(ws):
            frames.append(
                (ws.request.headers["Authorization"], json.loads(await ws.recv()))
            )
            await ws.send(json.dumps({"setupComplete": {}}))

        phone = AsyncMock()
        phone.receive_json.side_effect = asyncio.Event().wait
        store = Mock()
        store.youtube_routines.return_value = {"grandma's pick": {"phrase": "Grandma's pick"}}
        async with serve(upstream, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            await VoiceSession(
                phone, f"ws://127.0.0.1:{port}", token, vertex.model, "fixture", store
            ).run()
        auth, payload = frames[0]
        self.assertEqual(auth, "Bearer fixture-token")
        self.assertEqual(
            payload["setup"]["model"],
            "projects/fixture-project/locations/us-central1/publishers/google/models/gemini-3.8-live",
        )
        declarations = payload["setup"]["tools"][0]["functionDeclarations"]
        youtube = next(d for d in declarations if d["name"] == "youtube")
        self.assertEqual(youtube["parameters"]["properties"]["saved_phrase"]["enum"], ["Grandma's pick"])
        phone.send_json.assert_awaited_with({"type": "ready"})
