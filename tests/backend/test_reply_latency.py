import json
import unittest
from unittest.mock import AsyncMock

from backend.voice import VoiceSession


class ReplyLatencyTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = VoiceSession(AsyncMock(), "", "", "", "fixture", None)
        self.session.google = AsyncMock()
        self.session.inspect_speech = AsyncMock(return_value=(False, "none"))

    async def stream(self, *content):
        self.session.google.__aiter__.return_value = [json.dumps({"serverContent": x}) for x in content]
        await self.session.from_google()

    def frames(self):
        return [c.args[0] for c in self.session.phone.send_json.await_args_list if c.args[0]["type"] == "audio"]

    async def test_hindi_greeting_plays_first_chunk_before_turn_complete(self):
        await self.stream({"inputTranscription": {"text": "संगी कैसी हो?"}},
                          {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAA="}}]}})
        self.assertEqual(len(self.frames()), 1)
        self.session.inspect_speech.assert_not_awaited()
        self.assertFalse(self.session.ride.armed)

    async def test_other_languages_can_stream_after_conversation_intent(self):
        self.session.ride.reply = "Explícame el arco iris"
        self.assertTrue((await self.session.begin_reply({"kind": "chat", "language": "es"}))["ok"])
        await self.stream({"turnComplete": True})  # tool bookkeeping may end before the spoken reply
        await self.stream({"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAA="}}]}})
        self.assertEqual(len(self.frames()), 1)

    async def test_past_action_or_sensitive_status_cannot_enable_chat(self):
        self.session.ride.reply = "Is the booking pending?"
        await self.session.begin_reply({"kind": "chat"})
        self.assertFalse(self.session.chat_stream)
        self.session.action_context = True
        await self.stream({"inputTranscription": {"text": "hello"}},
                          {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAA="}}]}})
        self.assertFalse(self.frames())
        self.assertTrue(self.session.audio_buffer)

    def test_greeting_with_misheard_name_is_still_a_whole_greeting(self):
        from backend.reply_mode import is_greeting
        self.assertTrue(is_greeting("संगीत कैसी हो?"))
        self.assertFalse(is_greeting("संगी कैसी हो? मेरी राइड बुक करो।"))

    async def test_exact_missing_destination_request_works_if_provider_skips_routing(self):
        await self.stream({"inputTranscription": {"text": "Uber एक राइड बुक कर दोगे?"}},
                          {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAA="}}]}})
        self.assertTrue(self.frames())
        self.assertNotEqual(self.frames()[0]["data"], "AAA=")
        self.assertFalse(self.session.ride.armed)
        self.assertFalse(self.session.audio_buffer)
        from backend.reply_mode import generic_ride_language
        self.assertIsNone(generic_ride_language("Can you book an Uber to Mumbai airport?"))
        self.assertIsNone(generic_ride_language("Do not book an Uber"))
        self.assertIsNone(generic_ride_language("क्या मेरी राइड बुक हो गई?"))

    async def test_model_can_route_and_check_a_message_in_one_batch(self):
        self.session.google.__aiter__.return_value = [json.dumps({"toolCall": {"functionCalls": [
            {"id": "route", "name": "begin_reply", "args": {"kind": "chat", "language": "en"}},
            {"id": "safety", "name": "assess_message", "args": {"signals": ["requests_secret"]}},
        ]}})]
        await self.session.from_google()
        await self.session.worker
        self.assertEqual(self.session.completed["safety"]["level"], "high_risk")
        self.assertFalse(self.session.chat_stream)
        self.session.clear_fare_speech()

    async def test_city_question_cannot_replace_a_paid_review(self):
        self.session.ride.ask("review")
        self.session.ride.reply = "Airport"
        await self.session.begin_reply({"kind": "ask_city", "language": "en"})
        self.assertFalse(self.frames())
        self.assertFalse(self.session.ride.armed)

    async def test_cached_question_plays_once_and_never_authorizes_booking(self):
        self.session.ride.reply = "राइड बुक कर दोगे?"
        self.assertTrue((await self.session.begin_reply({"kind": "ask_destination", "language": "hi-IN"}))["ok"])
        count = len(self.frames())
        self.assertGreater(count, 0)
        await self.stream({"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAA="}}]},
                           "turnComplete": True})
        self.assertEqual(len(self.frames()), count)
        self.session.inspect_speech.assert_not_awaited()
        self.assertFalse(self.session.ride.armed)
        self.assertFalse(self.session.ride.ticket)
        await self.stream({"inputTranscription": {"text": "Airport"}})
        self.assertFalse(self.session.local_question)
        self.assertEqual(self.session.ride.reply, "Airport")

    async def test_fast_request_receipt_requires_a_successful_correlated_phone_result(self):
        for action, ok, state in [
            ("status", False, "searching_driver"), ("submit", True, "final_pickup"),
            ("quote", True, "searching_driver"), ("status", True, "driver_assigned"),
        ]:
            self.session.evidence.observe(action, {"ok": ok, "state": state})
            self.assertFalse(await self.session.speak_request("en"))
        self.session.evidence.tool_result("book_ride", {"ok": True, "state": "searching_driver"})
        self.assertFalse(await self.session.speak_request("en"))
        self.assertFalse(self.frames())
        self.session.evidence.observe("submit", {"ok": True, "state": "searching_driver"})
        self.assertFalse(await self.session.speak_request("bn"))
        self.assertTrue(await self.session.speak_request("hi-IN"))
        self.assertFalse(self.session.ride.armed)
        count = len(self.frames())
        self.assertGreater(count, 0)
        await self.stream({"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAA="}}]},
                           "outputTranscription": {"text": "Your booking number is 20."}, "turnComplete": True})
        self.assertEqual(len(self.frames()), count)
        self.assertFalse(self.session.audio_buffer)
        await self.stream({"inputTranscription": {"text": "Which car?"}})
        self.assertFalse(self.session.request_spoken)

    async def test_new_ride_after_failed_video_can_ask_for_the_destination_immediately(self):
        self.session.action_context = True
        self.session.evidence.tool_result("youtube", {"ok": False, "state": "youtube_unverified"})
        self.session.ride.reply = "एक Uber राइड बुक कर दो"
        await self.session.begin_reply({"kind": "ask_destination", "language": "hi"})
        self.assertTrue(self.frames())
        self.assertFalse(self.session.chat_stream)
        self.assertFalse(self.session.ride.armed)
        self.session.inspect_speech.assert_not_awaited()

    async def test_driver_watcher_reads_immediately_after_acknowledgement(self):
        import asyncio
        self.session.speech_complete.set()
        self.session.command = AsyncMock(return_value={"ok": True, "state": "driver_assigned",
            "details": {"driver": "Asha", "car": "Swift", "plate": "KA 01 AB 2345", "eta": "4 minutes"}})
        self.session.request_spoken = True
        await asyncio.wait_for(self.session.watch_driver({"ok": True, "state": "searching_driver"}), 0.5)
        self.session.command.assert_awaited_once_with("status", {})
        self.assertFalse(self.session.request_spoken)
        self.assertFalse(self.frames())  # The dynamic driver details still go through speech verification.

    async def test_assignment_clip_requires_a_successful_assignment_on_the_phone(self):
        self.session.evidence.tool_result("book_ride", {"ok": True, "state": "driver_assigned"})
        for action, ok, state in (("submit", True, "searching_driver"),
                                  ("status", False, "driver_assigned"), ("quote", True, "driver_assigned")):
            self.session.evidence.observe(action, {"ok": ok, "state": state})
            self.assertFalse(await self.session.speak_assignment("en"))
        self.assertFalse(self.frames())
        self.session.evidence.observe("status", {"ok": True, "state": "driver_assigned"})
        self.assertFalse(await self.session.speak_assignment("bn"))
        self.assertTrue(await self.session.speak_assignment("hi"))
        self.assertTrue(self.frames())
        self.assertFalse(self.session.ride.armed)
