import unittest
from unittest.mock import AsyncMock
from backend.voice import VoiceSession
from backend.information import current_weather


class CompanionTest(unittest.IsolatedAsyncioTestCase):
    async def test_date_during_review_invalidates_old_fare_without_touching_phone(self):
        phone = AsyncMock()
        session = VoiceSession(phone, "", "", "", "tester", None)
        session.respond = AsyncMock()
        session.ride.ask("review")
        await session.call({"id": "today", "name": "get_current_date", "args": {}})
        result = session.completed["today"]
        self.assertTrue(result["ok"])
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertEqual(session.ride.state, "idle")
        phone.send_json.assert_not_awaited()

    async def test_weather_requires_a_city(self):
        result = await current_weather("")
        self.assertFalse(result["ok"])
