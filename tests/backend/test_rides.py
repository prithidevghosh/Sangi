import tempfile
import unittest
from pathlib import Path
from backend.rides import Ride
from backend.store import BookingStore


class RideTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = BookingStore(Path(self.folder.name) / "state.sqlite3")
        self.actions = []

        async def execute(action, args):
            self.actions.append(action)
            if action == "submit":
                raise TimeoutError()
            if action == "stop":
                return {"ok": True}
            self.fail(action)

        self.ride = Ride("alice", self.store, execute)
        self.ride.quote = {
            "pickup": "P",
            "destination": "D",
            "vehicle": "Uber Go",
            "fare": "₹100",
        }
        self.ticket = self.ride.ask("review")["ticket"]

    async def test_expired_approval(self):
        self.ride.expires = 0
        self.ride.armed = True
        self.ride.reply = "yes"
        result = await self.ride.handle("book_ride", {"ticket": self.ticket})
        self.assertFalse(result["ok"])
        self.assertEqual(self.actions, [])

    async def test_decline_revokes_ticket(self):
        self.ride.armed = True
        self.ride.reply = "नहीं"
        result = await self.ride.handle("book_ride", {"ticket": self.ticket})
        self.assertFalse(result["ok"])
        self.assertEqual(self.actions, ["stop"])
        self.assertFalse(self.ride.ticket)

    async def test_disconnect_after_dispatch_survives_server_restart(self):
        self.ride.armed = True
        self.ride.reply = "yes"
        with self.assertRaises(TimeoutError):
            await self.ride.handle("book_ride", {"ticket": self.ticket})
        reopened = BookingStore(self.store.path)
        self.assertTrue(reopened.pending("alice"))
        self.assertFalse(reopened.reserve("alice", "duplicate"))
        self.assertFalse(reopened.pending("bob"))

    async def test_bike_request_only_quotes_an_offered_motorcycle(self):
        async def observe(action, args):
            if action == "select":
                return {"ok": True, "products": ["Uber Go", "Uber Moto"]}
            self.assertEqual(action, "quote")
            self.assertEqual(args["vehicle"], "Uber Moto")
            return {"ok": True, "pickup": "North gate", "fare": "₹85", **args}

        self.ride.execute = observe
        self.ride.vehicle = "bike"
        choice = self.ride.ask("choose_destination")
        self.ride.options = ["Howrah Station"]
        self.ride.reply, self.ride.armed = "first", True
        result = await self.ride.handle(
            "confirm_destination", {"ticket": choice["ticket"], "number": 1}
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["vehicle"], "Uber Moto")

    async def test_phone_cannot_substitute_another_destination_at_review(self):
        async def observe(action, args):
            if action == "select":
                return {"ok": True, "products": ["Uber Go"]}
            return {
                "ok": True,
                "pickup": "Home",
                "destination": "Another branch",
                "vehicle": "Uber Go",
                "fare": "₹120",
            }

        self.ride.execute = observe
        choice = self.ride.ask("choose_destination")
        self.ride.options = ["Library, north branch"]
        self.ride.reply = "first"
        self.ride.armed = True
        result = await self.ride.handle(
            "confirm_destination", {"ticket": choice["ticket"], "number": 1}
        )
        self.assertFalse(result["ok"])
        self.assertNotEqual(self.ride.state, "review")
