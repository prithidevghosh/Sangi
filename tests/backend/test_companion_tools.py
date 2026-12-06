import unittest
from unittest.mock import AsyncMock
from backend.voice import SETUP, VoiceSession


class CompanionToolsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = VoiceSession(AsyncMock(), "", "", "", "fixture", None)
        self.session.google = AsyncMock()
        self.session.command = AsyncMock()

    async def tool(self, name, args):
        await self.session.call({"id": name, "name": name, "args": args})
        return self.session.completed[name]

    def test_live_setup_advertises_each_tool_once(self):
        names = [d["name"] for t in SETUP["setup"]["tools"] for d in t["functionDeclarations"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue({"youtube", "assess_message", "check_recent_call", "book_ride"}.issubset(names))

    async def test_quoted_message_cannot_launch_a_second_action_or_authorize_a_ride(self):
        self.session.ride.ask("review")
        self.session.ride.armed = True
        report = await self.tool("assess_message", {"signals": ["requests_secret"]})
        self.assertEqual(report["level"], "high_risk")
        for name, args in [("youtube", {"action": "play", "query": "some video"}), ("book_ride", {})]:
            self.assertFalse((await self.tool(name, args))["ok"])
        self.session.command.assert_not_awaited()
        self.assertFalse(self.session.ride.armed)
        self.assertFalse(self.session.ride.ticket)

    async def test_call_checker_accepts_only_a_bounded_observation(self):
        self.assertFalse((await self.tool("check_recent_call", {"reported_request": "123456"}))["ok"])
        self.session.command.assert_not_awaited()
        self.session.command.return_value = {"ok": True, "level": "high", "source": "user_description"}
        result = await self.tool("check_recent_call", {"reported_request": "share_code"})
        self.assertEqual(result["source"], "user_description")
        self.session.command.assert_awaited_once_with("check_recent_call", {"reported_request": "share_code"})

    async def test_youtube_requires_speech_and_discards_old_booking_approval(self):
        args = {"action": "pause"}
        self.session.ride.ask("review")
        self.assertFalse((await self.tool("youtube", args))["ok"])
        self.session.command.assert_not_awaited()
        self.session.ride.reply = "Pause this video"
        self.session.command.return_value = {"ok": True, "state": "paused", "title": "An evening raga"}
        self.assertEqual((await self.tool("youtube", args))["state"], "paused")
        self.assertFalse(self.session.ride.ticket)

    async def test_video_audio_cannot_authorize_an_uber_request_in_the_same_session(self):
        self.session.media_may_be_playing = True
        self.session.ride.ask("review")
        self.session.ride.reply, self.session.ride.armed = "yes book it", True
        result = await self.tool("book_ride", {"ticket": self.session.ride.ticket})
        self.assertFalse(result["ok"])
        self.assertIn("Pause", result["message"])
        self.session.command.assert_not_awaited()

    async def test_no_private_spoken_message_in_safety_diagnostics(self):
        self.session.diagnostic_id = "00000000-0000-4000-8000-000000000001"
        self.session.rider_trace = "Can you check this private message?"
        await self.session.trace_rider_turn(True)
        self.assertNotIn("private message", str(self.session.phone.send_json.await_args_list))
        self.assertEqual(self.session.rider_trace, "")
