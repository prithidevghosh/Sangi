import asyncio
import json
import unittest
from unittest.mock import AsyncMock

from backend.voice import VoiceSession


class LiveTurnTest(unittest.IsolatedAsyncioTestCase):
    async def test_welcome_precedes_audio_and_cannot_repeat_in_a_conversation(self):
        phone = AsyncMock()
        phone.receive_json.side_effect = [{"type": "greet"}, {"type": "audio", "data": "AAA="}, {"type": "greet"}]
        session = VoiceSession(phone, "", "", "", "tester", None)
        session.ready = True
        session.google = AsyncMock()
        with self.assertRaises(ValueError):
            await asyncio.wait_for(session.from_phone(), 1)
        greeting, speech = [json.loads(call.args[0]) for call in session.google.send.await_args_list]
        self.assertTrue(greeting["clientContent"]["turnComplete"])
        self.assertEqual(speech["realtimeInput"]["audio"]["data"], "AAA=")
