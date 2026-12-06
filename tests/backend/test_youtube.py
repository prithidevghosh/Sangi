import unittest
from unittest.mock import AsyncMock

from backend.youtube import youtube


class YoutubeTest(unittest.IsolatedAsyncioTestCase):
    async def test_play_sends_exact_multilingual_search_and_returns_observed_title(self):
        device = AsyncMock(return_value={"ok": True, "state": "playing", "title": "শান্ত ভজন"})
        result = await youtube({"action": "play", "query": "  শান্ত ভজন  ", "title": "model guess"}, device)
        device.assert_awaited_once_with("youtube", {"action": "play", "query": "শান্ত ভজন"})
        self.assertEqual(result["title"], "শান্ত ভজন")

    async def test_launch_unreadable_or_conflicting_receipts_cannot_claim_playback(self):
        for receipt in ({"ok": True}, {"ok": "true", "state": "playing", "title": "song"},
                        {"ok": False, "state": "playing", "title": "song"},
                        {"ok": True, "state": "playing"}, {"ok": True, "state": "playing", "title": []},
                        {"ok": True, "state": {"x": "y"}}, {"ok": False, "reason": []}):
            result = await youtube({"action": "play", "query": "a bhajan"}, AsyncMock(return_value=receipt))
            self.assertFalse(result["ok"], receipt)
        for state in ("playing", "paused"):
            result = await youtube({"action": "search", "query": "bhajan"},
                                   AsyncMock(return_value={"ok": True, "state": state, "title": "song"}))
            self.assertFalse(result["ok"])

    async def test_choose_accepts_only_a_bounded_integer_result_number(self):
        cmd = AsyncMock(return_value={"ok": True, "state": "playing", "title": "second song"})
        for invalid in (0, 5, True, "2"):
            result = await youtube({"action": "choose", "number": invalid}, cmd)
            self.assertFalse(result["ok"])
        cmd.assert_not_awaited()
        self.assertTrue((await youtube({"action": "choose", "number": 2}, cmd))["ok"])
        cmd.assert_awaited_once_with("youtube", {"action": "choose", "number": 2})

    async def test_stalled_video_is_only_reported_as_open(self):
        result = await youtube({"action": "play", "query": "music"},
                               AsyncMock(return_value={"ok": True, "state": "video_opened", "title": "Music"}))
        self.assertEqual(result["state"], "video_opened")
        self.assertIn("couldn't verify", result["message"])

    async def test_controls_cannot_inject_a_deeplink_or_search_for_empty_titles(self):
        cmd = AsyncMock()
        for args in ({"action": "buy"}, {"action": "play", "query": "\u0001"}, {"action": "play"},
                     {"action": []}, {"action": "search", "query": " "}, {"action": "search", "query": 12}):
            self.assertFalse((await youtube(args, cmd))["ok"])
        cmd.assert_not_awaited()
        cmd.return_value = {"ok": True, "state": "paused", "title": "Bhajan"}
        result = await youtube({"action": "pause", "uri": "https://untrusted.example"}, cmd)
        cmd.assert_awaited_once_with("youtube", {"action": "pause"})
        self.assertTrue(result["ok"])

    async def test_pre_roll_is_not_a_playback_receipt(self):
        observation = {"ok": True, "state": "ad_before_video", "title": "Morning Bhajan"}
        for args in ({"action": "choose", "number": 1}, {"action": "play", "query": "morning bhajan"}):
            reply = await youtube(args, AsyncMock(return_value=observation))
            self.assertEqual(reply["state"], "ad_before_video")
            self.assertEqual(reply["title"], "Morning Bhajan")
        for action in ("pause", "resume", "status", "next"):
            result = await youtube({"action": action}, AsyncMock(return_value=observation))
            self.assertFalse(result["ok"])
