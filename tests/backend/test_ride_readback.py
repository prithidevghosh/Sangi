import asyncio
import base64
import json
import unittest
from unittest.mock import AsyncMock

from backend.readback import first_phrase
from backend.voice import VoiceSession


class ReadbackTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.phone = AsyncMock()
        self.s = VoiceSession(self.phone, "", "", "", "tester", None)
        self.s.google = AsyncMock()
        self.s.ride.ask("choose_vehicle")
        result = {"ok": True, "fares": {"Auto": "₹100", "Go Sedan": "₹200"}}
        self.s.evidence.observe("list_fares", result)
        self.s.evidence.tool_result("list_ride_fares", result)
        self.first = b"\x00\x20" * 24000 + bytes(5760)
        self.rest = b"\x00\x12" * 8000

    def played(self):
        return b"".join(base64.b64decode(c.args[0]["data"])
                        for c in self.phone.send_json.await_args_list if c.args[0]["type"] == "audio")

    async def feed(self, text="", audio=b"", **extra):
        c = dict(extra)
        if text:
            c["outputTranscription"] = {"text": text}
        if audio:
            c["modelTurn"] = {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": base64.b64encode(audio).decode()}}]}
        self.s.google.__aiter__.return_value = [json.dumps({"serverContent": c})]
        await self.s.from_google()

    async def start(self, verdict=(True, "none")):
        self.s.inspect_speech = AsyncMock(return_value=verdict)
        await self.feed("Auto costs a hundred rupees.", self.first)
        self.assertFalse(self.played())
        await self.s.prefix_review
        self.assertTrue(self.s.inspect_speech.await_args.args[-1]["opening_phrase_only"])
        self.assertEqual(self.s.inspect_speech.await_args.args[3], self.first)

    async def test_full_audio_verified_then_only_remaining_audio_is_played(self):
        await self.start()
        await self.feed(" Go Sedan costs two hundred rupees.", self.rest)
        self.assertEqual(self.played(), self.first)
        self.assertFalse(self.s.ride.armed)
        await self.feed(turnComplete=True)
        await self.s.delivery
        self.assertEqual(self.s.inspect_speech.await_args.args[3], self.first + self.rest)
        self.assertEqual(self.played(), self.first + self.rest)
        self.assertTrue(self.s.ride.armed)

    async def test_unsupported_tail_is_withheld_and_cannot_arm_the_ticket(self):
        await self.start()
        await self.feed(" Your booking number is 20.", self.rest)
        self.s.inspect_speech.return_value = (False, "none")
        await self.feed(turnComplete=True)
        await self.s.delivery
        self.assertEqual(self.played(), self.first)
        self.assertFalse(self.s.ride.armed)
        self.s.cancel_repair_timer()

    async def test_changed_receipt_and_early_approval_question_cannot_stream(self):
        await self.start()
        self.s.evidence.dispatch("submit")
        await self.feed(audio=self.rest)
        self.assertFalse(self.played())
        self.s.discard_output()
        self.setUp()
        await self.start((True, "review"))
        await self.feed(audio=self.rest)
        self.assertFalse(self.played())
        self.assertFalse(self.s.ride.armed)

    async def test_interruption_discards_prefix_and_no_midword_cut(self):
        self.assertIsNone(first_phrase("Auto, ₹165.42", self.first))
        self.assertIsNone(first_phrase("Auto, one hundred rupees.", self.rest * 4))
        await self.start()
        await self.feed(interrupted=True)
        await self.feed(turnComplete=True)
        self.assertFalse(self.played())
        self.assertFalse(self.s.ride.armed)

    async def test_opening_fact_can_finish_its_check_during_full_turn_review(self):
        partial_ready, full_started, full_ready = (asyncio.Event() for _ in range(3))
        async def inspect(model, token, words, pcm, facts):
            if facts.get("opening_phrase_only"):
                await partial_ready.wait()
            else:
                full_started.set()
                await full_ready.wait()
            return True, "none"
        self.s.inspect_speech = inspect
        await self.feed("Auto costs one hundred rupees.", self.first)
        await self.feed(" Go Sedan is two hundred.", self.rest, turnComplete=True)
        await asyncio.wait_for(full_started.wait(), 1)
        self.assertFalse(self.played())
        partial_ready.set()
        async with asyncio.timeout(1):
            while not self.played():
                await asyncio.sleep(0)
        self.assertEqual(self.played(), self.first)
        self.assertFalse(self.s.ride.armed)
        full_ready.set()
        await self.s.delivery
        self.assertEqual(self.played(), self.first + self.rest)

    async def test_repeated_bike_request_finishes_interrupted_question_without_submitting(self):
        s = self.s
        quote = {"vehicle": "Bike Saver", "pickup": "Gate", "destination": "Station", "fare": "₹136.73"}
        s.ride.quote = quote
        ticket = s.ride.ask("review")["ticket"]
        s.evidence.observe("quote", {"ok": True, **quote})
        s.evidence.tool_result("choose_ride_vehicle", {"ok": True, **quote})
        started, release = asyncio.Event(), asyncio.Event()
        async def audit(*args):
            started.set()
            await release.wait()
            return True, "review"
        s.inspect_speech = audit
        await self.feed("Book Bike Saver for 136 rupees and 73 paise?", self.rest, generationComplete=True)
        await asyncio.wait_for(started.wait(), 1)
        await self.feed(interrupted=True)
        self.assertFalse(self.played())
        self.assertFalse(s.ride.armed)
        await self.feed(inputTranscription={"text": "Bike Saver book kar do bas."})
        release.set()
        s.ride.execute = AsyncMock()
        await s.call({"id": "repeat", "name": "book_ride", "args": {"ticket": ticket}})
        self.assertEqual(self.played(), self.rest)
        self.assertTrue(s.completed["repeat"]["spoken"])
        self.assertTrue(s.ride.armed)
        self.assertFalse(s.ride.reply)
        s.ride.execute.assert_not_awaited()

    async def test_quote_opening_is_checked_before_the_transcript_and_cannot_arm_consent(self):
        self.s.ride.ask("review")
        self.s.evidence.observe("quote", {"ok": True, "vehicle": "Bike Saver", "fare": "₹136.73"})
        allow = asyncio.Event()
        async def check(model, token, words, pcm, facts):
            self.assertTrue(facts["audio_opening"])
            self.assertEqual(words, "")
            await allow.wait()
            return True, "none"
        self.s.inspect_speech = check
        await self.feed(audio=self.first)
        self.assertFalse(self.played())
        allow.set()
        await self.s.prefix_review
        self.assertGreater(len(self.played()), 0)
        self.assertEqual(self.played(), self.first[:self.s.prefix_size])
        self.assertFalse(self.s.ride.armed)
        await self.feed(interrupted=True)
        self.assertIsNone(self.s.prefix_review)

    async def test_rider_correction_during_pending_review_never_reaches_booking(self):
        s = self.s
        s.ride.quote = {"vehicle": "Bike Saver", "pickup": "Gate", "destination": "Station", "fare": "₹136.73"}
        ticket = s.ride.ask("review")["ticket"]
        s.evidence.observe("quote", {"ok": True, **s.ride.quote})
        verdict = asyncio.get_running_loop().create_future()
        s.pending_review = (ticket, self.rest, verdict, "Book the bike?")
        s.ride.reply = "Book the bike"
        s.ride.execute = AsyncMock()
        repeat = asyncio.create_task(s.call({"id": "repeat", "name": "book_ride", "args": {"ticket": ticket}}))
        await asyncio.sleep(0)
        await self.feed(inputTranscription={"text": "No, wait."})
        verdict.set_result((True, "review"))
        await repeat
        self.assertTrue(s.completed["repeat"]["busy"])
        self.assertFalse(self.played())
        self.assertFalse(s.ride.armed)
        s.ride.execute.assert_not_awaited()
