import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

from backend.store import BookingStore
from backend.youtube_routines import Routines, channel_id


CHANNEL = "UC" + "A" * 22
OTHER = "UC" + "B" * 22
VIDEO = "aBcDeFg1234"


class RoutineTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = BookingStore(Path(self.tmp.name) / "test.sqlite")
        self.one = Routines(self.store, "phone1")
        self.rows = [(CHANNEL, VIDEO, "Latest", datetime.now(timezone.utc))]
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(self.serve))
        self.addAsyncCleanup(self.client.aclose)
        self.observed = "@Singer"
        self.command = AsyncMock(side_effect=self.device)

    def serve(self, req):
        if req.url.path in {"/@Singer", "/@Other"}:
            canonical = CHANNEL if req.url.path == "/@Singer" else OTHER
            return httpx.Response(200, text=f'<link rel="canonical" href="https://www.youtube.com/channel/{canonical}">')
        assert req.url.path == "/feeds/videos.xml" and req.url.params["channel_id"] == CHANNEL
        entries = "".join(f"<entry><yt:channelId>{channel}</yt:channelId><yt:videoId>{video}</yt:videoId>"
                          f"<title>{title}</title><published>{when.isoformat()}</published></entry>"
                          for channel, video, title, when in self.rows)
        return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom" '
                              'xmlns:yt="http://www.youtube.com/xml/schemas/2015"><title>Singer</title>'
                              f'<author><uri>https://www.youtube.com/channel/{CHANNEL}</uri></author>{entries}</feed>')

    async def device(self, name, args):
        self.assertEqual(name, "youtube")
        if args["action"] == "routine_source":
            return {"ok": True, "source": "@Singer"}
        self.assertEqual(args, {"action": "open_upload", "videoId": VIDEO, "title": "Latest"})
        return {"ok": True, "state": "playing", "title": "Latest", "source": self.observed}

    async def ask(self, action, turn=1, routine=None):
        return await (routine or self.one).run({"action": action, "phrase": "Mera Satsang"},
                                               self.command, self.client, turn)

    async def test_restart_reordered_feed_and_lookalike(self):
        first = await self.ask("teach_routine")
        self.assertEqual(first["state"], "routine_saved")
        self.assertFalse((await self.ask("teach_routine"))["ok"])
        restarted = Routines(self.store, "phone1")
        await restarted.load()
        yesterday = datetime.now(timezone.utc) - timedelta(days=1)
        self.rows.insert(0, (OTHER, "x" * 11, "Latest", datetime.now(timezone.utc)))
        self.rows.insert(0, (CHANNEL, "y" * 11, "Old", yesterday))
        self.assertEqual((await self.ask("play_routine", routine=restarted))["state"], "playing")
        self.observed = "@Other"
        self.assertFalse((await self.ask("play_routine", routine=restarted))["ok"])
        other_phone = Routines(self.store, "phone2")
        await other_phone.load()
        self.assertFalse((await self.ask("play_routine", routine=other_phone))["ok"])
        self.assertEqual((await self.ask("forget_routine"))["state"], "routine_removed")
        await restarted.load()
        self.assertFalse((await self.ask("play_routine", routine=restarted))["ok"])

    async def test_older_upload_requires_a_new_turn_and_one_use_offer(self):
        await self.ask("teach_routine")
        self.rows = [(CHANNEL, VIDEO, "Latest", datetime.now(timezone.utc) - timedelta(days=1))]
        self.command.reset_mock()
        self.assertEqual((await self.ask("play_routine"))["state"], "offer_latest")
        self.assertFalse((await self.ask("accept_latest"))["ok"])
        self.command.assert_not_awaited()
        await self.ask("play_routine", 2)
        self.assertEqual((await self.ask("accept_latest", 3))["state"], "playing")
        self.assertFalse((await self.ask("accept_latest", 4))["ok"])

    async def test_source_must_be_youtube_and_upload_must_be_observed(self):
        with self.assertRaises(ValueError):
            await channel_id("https://evil.example/@Singer", self.client)
        await self.ask("teach_routine")
        self.rows = [(OTHER, VIDEO, "Latest", datetime.now(timezone.utc))]
        self.command.reset_mock()
        self.assertFalse((await self.ask("play_routine"))["ok"])
        self.command.assert_not_awaited()

    async def test_network_outage_leaves_saved_preferences_usable(self):
        await self.ask("teach_routine")
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(503))) as down:
            result = await self.one.run({"action": "play_routine", "phrase": "mera satsang"},
                                        self.command, down, 2)
        self.assertFalse(result["ok"])
        self.assertEqual((await self.ask("play_routine", 3))["state"], "playing")
