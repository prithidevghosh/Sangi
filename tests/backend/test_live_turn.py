import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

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


    async def test_assignment_announces_new_visible_fields_without_repeating_or_booking(self):
        session = VoiceSession(AsyncMock(), "", "", "", "tester", None)
        session.google = AsyncMock()
        session.speech_complete.set()
        def observation(**fields):
            return {"ok": True, "state": "driver_assigned", "details": fields}
        session.command = AsyncMock(side_effect=[
            {"state": "REQUESTED"}, {"ok": True, "state": "searching_driver"},
            observation(driver="Asha"), observation(driver="Asha"),
            observation(driver="Asha", car="White Swift", plate="KA 01 AB 2345", eta="4 min", pin="1234"),
        ])
        with patch("backend.voice.TRIP_STATUS_INTERVAL", 0):
            await session.watch_driver({"ok": True, "state": "searching_driver"})
        messages = [json.loads(c.args[0])["realtimeInput"]["text"] for c in session.google.send.await_args_list]
        self.assertEqual(len(messages), 2)
        self.assertIn("Asha", messages[0])
        self.assertNotIn("Asha", messages[1])
        for part in ("White Swift", "KA 01 AB 2345", "4 min"):
            self.assertIn(part, messages[1])
        self.assertNotIn("1234", messages[1])
        self.assertTrue(all(c.args == ("status", {}) for c in session.command.await_args_list))

    async def test_status_question_during_pickup_waits_for_the_actual_result(self):
        session = VoiceSession(AsyncMock(), "", "", "", "tester", None)
        session.google = AsyncMock()
        started, finished = asyncio.Event(), asyncio.Event()
        result = {"ok": True, "state": "need_pickup", "question_to_ask": "Which landmark?"}
        async def lookup(name, args):
            session.ride.state = "pickup_lookup"
            started.set()
            await finished.wait()
            session.ride.state = "need_pickup"
            return result
        session.ride.handle = AsyncMock(side_effect=lookup)
        async def messages():
            yield json.dumps({"toolCall":{"functionCalls":[{"id":"original", "name":"set_ride_destination"}]}})
            await started.wait()
            yield json.dumps({"toolCall":{"functionCalls":[{"id":"followup", "name":"ride_status"}]}})
            finished.set()
            await session.worker
        session.google.__aiter__.side_effect = messages
        await asyncio.wait_for(session.from_google(), 2)
        replies = [json.loads(c.args[0])["toolResponse"]["functionResponses"][0]
                   for c in session.google.send.await_args_list]
        self.assertEqual([(r["id"], r["response"]) for r in replies],
                         [("original", result), ("followup", result)])
        session.ride.handle.assert_awaited_once()
        session.clear_fare_speech()

    async def test_silent_fare_result_requests_speech_once_without_reissuing_a_device_command(self):
        session = VoiceSession(AsyncMock(), "", "", "", "tester", None)
        session.google = AsyncMock()
        with patch("backend.voice.FARE_AUDIO_GRACE_SECONDS", 0):
            await session.respond("id", "list_ride_fares", {"ok": False, "message": "No visible fares"})
            await session.fare_speech
        messages = [json.loads(call.args[0]) for call in session.google.send.await_args_list]
        self.assertIn("toolResponse", messages[0])
        self.assertIn("speak", messages[1]["realtimeInput"]["text"])
        self.assertEqual(len(messages), 2)
        session.phone.send_json.assert_not_awaited()

    async def test_fare_reminder_is_cancelled_on_audio_or_new_rider_input(self):
        for content in ({"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAA="}}]}},
                        {"inputTranscription": {"text": "stop"}}, {"interrupted": True}):
            session = VoiceSession(AsyncMock(), "", "", "", "tester", None)
            session.google = AsyncMock()
            session.google.__aiter__.return_value = [json.dumps({"serverContent": content})]
            await session.respond("id", "confirm_destination", {"ok": True})
            task = session.fare_speech
            await session.from_google()
            await asyncio.gather(task, return_exceptions=True)
            self.assertTrue(task.cancelled())
            session.google.send.assert_awaited_once()
