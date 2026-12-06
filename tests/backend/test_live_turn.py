import asyncio
import json
import unittest
from unittest.mock import AsyncMock

from backend.voice import VoiceSession


class LiveTurnTest(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_welcome_never_speaks_for_the_rider(self):
        phone = AsyncMock()
        phone.receive_json.side_effect = [{"type": "greet"}, {"type": "audio", "data": "AAA="}, {"type": "greet"}, {"type": "invalid"}]
        session = VoiceSession(phone, "", "", "", "tester", None)
        session.ready = True
        session.google = AsyncMock()
        with self.assertRaises(ValueError):
            await asyncio.wait_for(session.from_phone(), 1)
        speech, = [json.loads(call.args[0]) for call in session.google.send.await_args_list]
        self.assertEqual(speech["realtimeInput"]["audio"]["data"], "AAA=")

    async def test_diagnostics_are_opt_in_and_preserve_native_script(self):
        phone = AsyncMock()
        session = VoiceSession(phone, "", "", "", "fixture", None)
        session.google = AsyncMock()
        result = {"ok": True, "options": ["কলকাতা"], "ticket": "private-ticket"}
        await session.respond("call", "search_destination", result)
        phone.send_json.assert_not_awaited()
        session.diagnostic_id = "00000000-0000-4000-8000-000000000001"
        await session.respond("call", "search_destination", result)
        event = phone.send_json.await_args.args[0]
        self.assertEqual(event["detail"]["result"], {"ok": True, "options": ["কলকাতা"]})
        self.assertEqual(event["event"], "tool_result")
