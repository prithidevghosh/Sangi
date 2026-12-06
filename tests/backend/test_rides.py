import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock
from backend.rides import Ride, spoken_places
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

    def test_speech_shortens_distinct_places_and_keeps_branch_differences(self):
        self.assertEqual(spoken_places([
            "Terminal 2 · International Airport, Bengaluru, Karnataka",
            "Chaayos Cafe | Airport Arrivals · Ground, Bengaluru, Karnataka",
            "Watch Store - Airport T2 · Bengaluru, Karnataka",
        ]), ["Terminal 2", "Chaayos Cafe", "Watch Store"])
        self.assertEqual(spoken_places(["Airport · Terminal 1, Bengaluru", "Airport · Terminal 2, Bengaluru"]),
                         ["Airport, Terminal 1", "Airport, Terminal 2"])
        self.assertEqual(spoken_places(["16, Cross Road · Park Layout, City, State"], pickup=True),
                         ["16, Cross Road, Park Layout"])

    async def test_repeated_destination_title_waits_for_first_or_locality(self):
        from unittest.mock import AsyncMock
        ride = self.ride
        options = ["Marathahalli Bridge · Lakshminarayana Pura, Bengaluru",
                   "Marathahalli Bridge · Marathalli Bridge, Subbaiah Reddy Colony, Bengaluru"]
        result = ride.choices({"ok": True, "options": options}, "destination")
        self.assertIn("Subbaiah Reddy Colony", result["spoken_options"][1])
        ride.reply, ride.armed = "Marathahalli Bridge.", True
        ride.execute = AsyncMock()
        again = await ride.handle("confirm_destination", {"ticket": result["ticket"], "number": 2})
        self.assertEqual(again["state"], "choose_destination")
        ride.execute.assert_not_awaited()
        ride.reply, ride.armed = "First wala.", True
        ride.execute.side_effect = [{"ok": True, "canListFares": True},
                                   {"ok": True, "fares": {"Auto": "₹125"}, "destination": options[0], "pickup": "Park Gate"}]
        menu = await ride.handle("confirm_destination", {"ticket": result["ticket"], "number": 1})
        self.assertEqual(menu["fares"], {"Auto": "₹125"})
        self.assertEqual(ride.execute.await_args_list[0].args[1]["destination"], options[0])

    async def test_correction_rereads_full_address_even_if_the_options_reorder(self):
        from unittest.mock import AsyncMock
        import time
        r = self.ride
        r.options = ["Bridge · North", "Bridge · South"]
        r.trip_destination, r.confirmed_pickup = r.options[1], "Park Gate"
        r.last_drop_ticket, r.last_drop_expires = "original-choices", time.monotonic()+60
        r.reply, r.state, r.destination_query = "First wala", "fare_lookup", "Bridge"
        r.execute = AsyncMock(side_effect=[{"ok": True, "options": list(reversed(r.options))},
                                           {"ok": True, "canListFares": True},
                                           {"ok": True, "fares": {"Auto": "₹100"}, "pickup": "Park Gate",
                                            "destination": "Bridge · North"}])
        result = await r.handle("confirm_destination", {"ticket": "original-choices", "number": 1})
        self.assertEqual(result["destination"], "Bridge · North")
        self.assertEqual([c.args[0] for c in r.execute.await_args_list], ["resume_destination", "select", "list_fares"])

    async def test_screen_only_fares_are_spoken_without_creating_a_paid_quote(self):
        from unittest.mock import AsyncMock
        self.ride.execute = AsyncMock(return_value={"ok": True, "fares": {"Auto": "₹125"}, "displayOnly": True})
        visible = await self.ride.read_fares()
        self.assertTrue(visible["displayOnly"])
        self.assertEqual(visible["fares"], {"Auto": "₹125"})
        self.assertFalse(self.ride.ticket)
        self.assertFalse(self.ride.fares)
        self.assertFalse(self.ride.armed)

    async def test_changed_route_can_report_screen_prices_but_cannot_create_a_payment_ticket(self):
        from unittest.mock import AsyncMock
        self.ride.confirmed_pickup = "55, 1st Cross Road · Near Park"
        self.assertTrue(self.ride.matches_pickup("55, 1st Cross Rd"))
        self.assertFalse(self.ride.matches_pickup("56, 1st Cross Rd"))
        self.ride.trip_destination = "Bridge · South"
        self.ride.execute = AsyncMock(return_value={"ok": True, "fares": {"Auto": "₹123.45"},
                                                    "destination": "Bridge · North", "pickup": "55, 1st Cross Rd"})
        visible = await self.ride.read_fares()
        self.assertEqual(visible["fares"], {"Auto": "₹123.45"})
        self.assertTrue(visible["displayOnly"])
        self.assertFalse(self.ride.ticket)
        self.assertFalse(self.ride.armed)

    def test_rider_can_interrupt_pickup_prompt_but_not_fare_approval(self):
        for state in ["choose_pickup", "choose_vehicle", "review"]:
            self.ride.ask(state)
            self.ride.listen({"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm"}}]}})
            self.ride.listen({"interrupted": True})
            self.ride.listen({"inputTranscription": {"text": "Change the pickup"}})
            self.assertEqual(self.ride.armed, state != "review")
            self.assertEqual(self.ride.reply, "Change the pickup")

    async def test_booking_from_price_list_only_prepares_the_named_ride(self):
        async def execute(action, args):
            self.actions.append(action)
            if action == "quote":
                return {"ok": True, **args, "pickup": "Park Gate", "fare": "₹827.53"}
            self.assertEqual(action, "submit")
            return {"ok": True, "state": "searching_driver"}
        self.ride.execute = execute
        self.ride.trip_destination = "Airport"
        self.ride.fares = {"Uber Go AC": "₹827.53", "Non AC Saver": "₹780.81"}
        menu = self.ride.ask("choose_vehicle")
        self.ride.reply, self.ride.armed = "Uber Go AC बुक कर दो", True
        clarify = await self.ride.handle("book_ride", {"ticket": menu["ticket"]})
        self.assertEqual(clarify["state"], "choose_vehicle")
        self.assertEqual(self.actions, [])
        review = await self.ride.handle("book_ride", {"ticket": menu["ticket"], "vehicle": "Uber Go AC"})
        self.assertEqual(review["state"], "review")
        self.assertFalse((await self.ride.handle("book_ride", {"ticket": review["ticket"]}))["ok"])
        self.assertEqual(self.actions, ["quote"])
        self.ride.reply, self.ride.armed = "हाँ", True
        self.assertEqual((await self.ride.handle("book_ride", {"ticket": review["ticket"]}))["state"], "searching_driver")
        self.assertEqual(self.actions, ["quote", "submit"])

    async def test_android_review_status_is_a_quote_even_without_an_ok_field(self):
        from unittest.mock import AsyncMock
        self.ride.execute = AsyncMock(return_value={"state": "REVIEW", "message": "Auto · ₹165.42"})
        actual = await self.ride.handle("ride_status", {})
        self.assertEqual(actual["booking_status"], "not_requested")
        self.assertFalse(self.ride.armed)
        self.assertFalse(self.store.pending("alice"))
        self.ride.execute.assert_awaited_once_with("status", {})

    async def test_reopened_status_never_replays_a_booking_or_reads_old_display_text(self):
        device = AsyncMock()
        ride = Ride("alice", self.store, device)
        device.return_value = {"state": "IDLE", "lastRideState": "quote_only"}
        result = await ride.handle("ride_status", {})
        self.assertEqual(result["booking_status"], "not_requested")
        self.assertFalse(ride.ticket)
        self.assertTrue(self.store.reserve("alice", "reserved-before-tap"))
        for receipt in [
            {"state": "IDLE", "lastRideState": "quote_only"},
            {"state": "REQUESTED", "message": "Uber shows a driver assigned."},
        ]:
            device.return_value = receipt
            uncertain = await ride.handle("ride_status", {})
            self.assertEqual(uncertain["state"], "UNCERTAIN")
            self.assertNotIn("assigned", uncertain["message"])
        now = {"ok": True, "state": "driver_assigned", "details": {"driver": "Asha"}}
        device.return_value = now
        self.assertEqual(await ride.handle("ride_status", {}), now)
        self.assertEqual(self.store.operation("alice"), "reserved-before-tap")
        self.assertEqual([c.args for c in device.await_args_list], [("status", {"openUber": True})] * 4)

    async def test_unfocused_status_distinguishes_local_attempt_history_and_absence(self):
        device = AsyncMock()
        ride = Ride("alice", self.store, device)
        for receipt, expected in [
            ({"state": "IDLE", "message": "Ready for a ride."}, "unknown_ride_status"),
            ({"state": "UNCERTAIN", "localPending": True}, "UNCERTAIN"),
            ({"state": "UNCERTAIN", "lastRideState": "driver_assigned", "lastRideAt": 1000}, "last_observed"),
        ]:
            device.return_value = receipt
            result = await ride.handle("ride_status", {})
            self.assertEqual(result["state"], expected)
            if expected == "last_observed":
                self.assertIn("current ride status is unverified", result["message"])
                self.assertNotIn("details", result)
        self.assertFalse(self.store.pending("alice"))

    async def test_auto_approval_requires_a_fresh_unambiguous_reply(self):
        from unittest.mock import AsyncMock
        self.ride.execute = AsyncMock(return_value={"ok": True, "state": "searching_driver"})
        for reply in ("20", "২০", "yes but change the fare", "अरे बुक कीजिए ऑटो भाई"):
            self.ride.reply, self.ride.armed = reply, True
            result = await self.ride.handle("book_ride", {"ticket": self.ride.ticket})
            self.assertEqual(result["booking_status"], "not_requested")
            self.assertFalse(self.ride.armed)
        self.ride.execute.assert_not_awaited()
        self.ride.quote["vehicle"] = "Auto"
        for reply in ("अरे, बुक कीजिए ऑटो भाई।", "हां, कर दीजिए।"):
            ticket = self.ride.ask("review")["ticket"]
            self.ride.reply, self.ride.armed = reply, True
            self.assertEqual((await self.ride.handle("book_ride", {"ticket": ticket}))["state"], "searching_driver")
            self.assertTrue(self.store.release("alice", ticket))
        self.assertEqual(self.ride.execute.await_count, 2)

    async def test_bike_saver_realme_selection_then_separate_named_approval(self):
        from unittest.mock import AsyncMock
        from backend.rides import match_product
        ride = self.ride
        ride.confirmed_pickup, ride.trip_destination = "Park Gate", "Station"
        ride.fares = {"Auto": "₹368.12", "Bike Saver": "₹136.73"}
        ride.execute = AsyncMock(side_effect=[
            {"ok": True, "pickup": "Park Gate", "destination": "Station", "vehicle": "Bike Saver", "fare": "₹136.73"},
            {"ok": True, "state": "searching_driver"},
        ])
        menu = ride.ask("choose_vehicle")
        ride.reply, ride.armed = "Bike Saver book kar do bas.", True
        review = await ride.handle("choose_ride_vehicle", {"vehicle": "bike", "ticket": menu["ticket"]})
        self.assertEqual(review["fare"], "₹136.73")
        self.assertIn("one short question", review["instruction"])
        for words in ("Book kar rahe ho kya", "don't book the bike", "book the Auto", "book the bike tomorrow"):
            self.assertFalse(ride.approves_payment("book_ride", words.lower()))
        self.assertIsNone(match_product("bike", ["Bike Saver", "Uber Moto"]))
        for words in ("book the bike", "bike saver book kar do bas", "बाइक सेवर बुक कर दो"):
            self.assertTrue(ride.approves_payment("book_ride", words))
        ride.reply = "Book the bike"
        refused = await ride.handle("book_ride", {"ticket": review["ticket"]})
        self.assertFalse(refused["ok"])
        self.assertEqual(ride.execute.await_count, 1)
        ride.reply, ride.armed = "Bike Saver book kar do.", True
        result = await ride.handle("book_ride", {"ticket": review["ticket"]})
        self.assertEqual(result["state"], "searching_driver")
        self.assertEqual([call.args[0] for call in ride.execute.await_args_list], ["quote", "submit"])

    async def test_uberxl_polite_confirmation_after_verified_price_submits_once(self):
        from unittest.mock import AsyncMock
        from backend.rides import normalize
        ride = self.ride
        ride.quote.update(vehicle="UberXL", fare="₹563.12")
        ride.fares = {"Auto": "₹223.78", "UberXL": "₹563.12"}
        ride.execute = AsyncMock(return_value={"ok": True, "state": "searching_driver"})
        for words in ("हां जी, बुक कर दो।", "हाँ जी, बुक कर दीजिए।", "haan ji, book kar do",
                      "हाँ जी, उबर एक्स एल बुक कर दो।", "जी हाँ, बुक कर दो।"):
            self.assertTrue(ride.approves_payment("book_ride", normalize(words)), words)
        for words in ("हाँ जी, बुक मत कर दो", "हां जी, बुक कर दो क्या?", "हां जी, ऑटो बुक कर दो",
                      "haan ji but wait", "हाँ जी अगर किराया कम हो तो बुक कर दो"):
            self.assertFalse(ride.approves_payment("book_ride", normalize(words)), words)
        ride.reply, ride.armed = "हां जी, बुक कर दो।", True
        ticket = ride.ticket
        self.assertEqual((await ride.handle("book_ride", {"ticket": ticket}))["state"], "searching_driver")
        self.assertFalse((await ride.handle("book_ride", {"ticket": ticket}))["ok"])
        ride.execute.assert_awaited_once_with("submit", ride.quote)

    def test_equivalent_hindi_pickup_confirmations_remain_pickup_only(self):
        from backend.rides import normalize
        for words in ("हाँ, यहीं से पिकअप कर लो।", "हां, यहीं से पिकअप कर लो।", "haan yahin se pickup kar lo"):
            self.assertTrue(self.ride.approves_payment("confirm_pickup_spot", normalize(words)))
            self.assertFalse(self.ride.approves_payment("book_ride", normalize(words)))
        self.assertFalse(self.ride.approves_payment("confirm_pickup_spot", normalize("हां लेकिन गेट बदलो")))

    async def test_realme_final_bike_pickup_accepts_each_spoken_answer_once(self):
        from unittest.mock import AsyncMock
        ride = self.ride
        for words in ("हां, सही है।", "हां, सही है, बुक कर दो।", "Haan ji, sahi hai, book kar do",
                      "Yes, that's right, book it."):
            with self.subTest(words=words):
                ride.execute = AsyncMock(return_value={"ok": True, "state": "searching_driver"})
                prompt = ride.booking_result({"ok": True, "state": "final_pickup", "spotId": "visible-pin",
                                              "pickup": "Market Gate", "pin": "Station Road"})
                args = {"ticket": prompt["ticket"]}
                ride.reply = words
                self.assertFalse((await ride.handle("confirm_pickup_spot", args))["ok"])
                ride.execute.assert_not_awaited()
                ride.reply, ride.armed = words, True
                self.assertEqual((await ride.handle("confirm_pickup_spot", args))["state"], "searching_driver")
                self.assertFalse((await ride.handle("confirm_pickup_spot", args))["ok"])
                ride.execute.assert_awaited_once_with("confirm_pickup_spot", {"spotId": "visible-pin"})
                self.assertFalse(ride.approves_payment("book_ride", words))
        for words in ("हां, सही है?", "हां, सही है, लेकिन रुको", "सही नहीं है", "हाँ, सही है, गेट बदलो",
                      "अगर सही है तो बुक कर दो", "sahi hai kya", "yes that's right but change the pin"):
            self.assertFalse(ride.approves_payment("confirm_pickup_spot", words), words)

    async def test_final_pickup_requires_an_independent_answer_for_the_visible_pin(self):
        async def execute(action, args):
            self.actions.append(action)
            if action == "submit":
                return {"ok": True, "state": "final_pickup", "spotId": "first", "pickup": "Gate 2", "pin": "Lake Road"}
            if args == {"spotId": "first"}:
                return {"ok": True, "state": "final_pickup", "spotId": "second", "pickup": "Gate 2", "pin": "Park Road"}
            self.assertEqual(args, {"spotId": "second"})
            return {"ok": True, "state": "searching_driver"}
        self.ride.execute = execute
        self.ride.reply, self.ride.armed = "yes", True
        initial = await self.ride.handle("book_ride", {"ticket": self.ticket})
        self.assertIn("Lake Road", initial["question_to_ask"])
        self.assertNotEqual(self.ticket, initial["ticket"])
        self.ride.reply = "yes"  # The previous question did not pass the speech check.
        repeated = await self.ride.handle("confirm_pickup_spot", {"ticket": initial["ticket"]})
        self.assertFalse(repeated["ok"])
        self.assertEqual(repeated["question_to_ask"], initial["question_to_ask"])
        self.assertEqual(repeated["ticket"], initial["ticket"])
        self.assertFalse(self.ride.armed)
        self.assertEqual(self.actions, ["submit"])
        self.ride.reply, self.ride.armed = "हाँ यही सही है", True
        changed = await self.ride.handle("confirm_pickup_spot", {"ticket": initial["ticket"]})
        self.assertIn("Park Road", changed["question_to_ask"])
        self.assertNotEqual(initial["ticket"], changed["ticket"])
        self.assertEqual((await self.ride.handle("book_ride", {"ticket": initial["ticket"]}))["state"], "final_pickup")
        self.ride.reply, self.ride.armed = "yes", True
        result = await self.ride.handle("confirm_pickup_spot", {"ticket": changed["ticket"]})
        self.assertEqual(result["state"], "searching_driver")
        self.assertFalse((await self.ride.handle("confirm_pickup_spot", {"ticket": changed["ticket"]}))["ok"])
        self.assertEqual(self.actions, ["submit", "confirm_pickup_spot", "confirm_pickup_spot"])
        self.assertTrue(self.store.pending("alice"))

    async def test_old_checkpoint_allows_new_search_after_uber_is_ready(self):
        self.store.reserve("alice", "earlier-tap")
        async def device(action, args):
            self.actions.append(action)
            if action == "prepare_new_ride":
                self.assertTrue(args["riderReportsNoRide"])
                return {"ok": True, "state": "new_ride_ready"}
            self.assertEqual((action, args["address"]), ("search", "Sarjapur"))
            return {"ok": True, "options": ["Sarjapur · Main Gate"]}
        self.ride.reset()
        self.ride.execute = device
        self.ride.reply = "There is no unfinished ride. Start the new one."
        result = await self.ride.handle("set_ride_destination", {"address":"Sarjapur", "previous_ride_inactive": True})
        self.assertEqual(result["state"], "choose_destination")
        self.assertEqual(self.actions, ["prepare_new_ride", "search"])
        self.assertFalse(self.store.pending("alice"))

    async def test_active_or_unreadable_uber_screen_does_not_erase_the_checkpoint(self):
        self.store.reserve("alice", "earlier-tap")
        for state in ("driver_assigned", "searching_driver", "unknown_ride_status"):
            async def device(action, args):
                self.assertEqual(action, "prepare_new_ride")
                return {"ok": False, "state": state}
            self.ride.execute = device
            self.ride.reply = "start a ride from here"
            result = await self.ride.handle("start_current_pickup", {})
            self.assertEqual(result["state"], state)
            self.assertEqual(self.store.operation("alice"), "earlier-tap")

    async def test_repeat_current_location_retries_pickup_and_keeps_sarjapur(self):
        replies = [
            ("search", {"ok": True, "pickupRequired": True}),
            ("locate_pickup", {"ok": True}),
            ("search_current_pickup", {"ok": False, "pickupRequired": True, "waitingFor": "trip_planner"}),
            ("locate_pickup", {"ok": True}),
            ("search_current_pickup", {"ok": True, "options": ["Market Gate"]}),
            ("select_pickup", {"ok": True}),
            ("resume_destination", {"ok": True, "options": ["Sarjapur · Bus Stand"]}),
        ]
        async def device(action, args):
            expected, reply = replies.pop(0)
            self.assertEqual(action, expected)
            if action == "resume_destination":
                self.assertEqual(args["address"], "Sarjapur")
            return reply
        self.ride.execute = device
        self.ride.reply = "current location se Sarjapur tak jana hai"
        failed = await self.ride.handle("set_ride_destination", {"address": "Sarjapur", "use_current_pickup": True})
        self.assertEqual(failed["state"], "need_pickup")
        self.assertIn("pickup field", failed["question_to_ask"])
        self.assertEqual(await self.ride.handle("ride_status", {}), failed)
        self.ride.reply = "pickup location current location hai"
        found = await self.ride.handle("start_current_pickup", {})
        self.assertEqual(found["saved_destination"], "Sarjapur")
        self.assertEqual(found["pickup_options"], ["Market Gate"])
        self.ride.armed, self.ride.reply = True, "हाँ"
        drop = await self.ride.handle("confirm_pickup", {"number": 1, "ticket": found["ticket"]})
        self.assertEqual(drop["options"], ["Sarjapur · Bus Stand"])
        self.assertEqual(replies, [])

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

    async def test_interrupted_fare_lookup_can_be_retried_without_selecting_addresses_again(self):
        async def device(command, args):
            self.assertEqual((command, args), ("list_fares", {"destination": "Museum"}))
            return {"ok": True, "pickup": "Gate", "destination": "Museum", "fares": {"Moto": "₹80"}}

        self.ride.execute = device
        self.ride.trip_destination = "Museum"
        self.ride.can_list_fares = True
        old_review = self.ride.ask("review")["ticket"]
        self.assertTrue(self.ride.interrupt())
        self.assertFalse((await self.ride.handle("book_ride", {"ticket": old_review}))["ok"])
        self.assertEqual((await self.ride.handle("list_ride_fares", {}))["fares"], {"Moto": "₹80"})

    async def test_price_comparison_refreshes_fares_and_revokes_old_booking_ticket(self):
        trip = "Museum"
        prices = {"Auto": "₹125", "Uber Moto": "₹74", "Go Sedan": "₹280"}
        async def device(command, args):
            self.actions.append(command)
            if command == "select":
                return {"ok": True, "products": ["Auto"], "canListFares": True}
            if command == "list_fares":
                return {"ok": True, "destination": trip, "pickup": "Park gate", "fares": prices.copy()}
            self.assertEqual(command, "quote")
            self.assertEqual(args["vehicle"], "Go Sedan")
            return {"ok": True, **args, "pickup": "Park gate", "fare": prices["Go Sedan"]}

        self.ride.execute = device
        self.ride.fare_only = True
        self.ride.options = [trip]
        dest = self.ride.ask("choose_destination")
        self.ride.reply, self.ride.armed = "हाँ", True
        menu = await self.ride.handle("confirm_destination", {"ticket": dest["ticket"], "number": 1})
        self.assertEqual(menu["fares"], prices)
        self.assertEqual(self.actions, ["select", "list_fares"])
        self.ride.reply, self.ride.armed = "sedan please", True
        review = await self.ride.handle("choose_ride_vehicle", {"ticket": menu["ticket"], "vehicle": "sedan"})
        self.assertEqual(review["vehicle"], "Go Sedan")
        prices["Uber Moto"] = "₹82"
        refreshed = await self.ride.handle("list_ride_fares", {})
        self.assertEqual(refreshed["fares"]["Uber Moto"], "₹82")
        self.ride.reply, self.ride.armed = "yes", True
        denied = await self.ride.handle("book_ride", {"ticket": review["ticket"]})
        self.assertFalse(denied["ok"])
        self.assertNotIn("submit", self.actions)

    async def test_switch_from_auto_review_reads_new_vehicle_before_approval(self):
        async def device(command, args):
            self.actions.append(command)
            if command == "list_fares":
                return {"ok": True, "destination": "Museum", "pickup": "Gate",
                        "fares": {"Auto": "₹100", "Uber Moto": "₹70"}}
            self.assertEqual((command, args["vehicle"]), ("quote", "Uber Moto"))
            return {"ok": True, **args, "pickup": "Gate", "fare": "₹70"}

        self.ride.execute = device
        self.ride.trip_destination, self.ride.can_list_fares = "Museum", True
        self.ride.reply, self.ride.armed = "switch to bike", True
        next_review = await self.ride.handle("choose_ride_vehicle", {"ticket": self.ticket, "vehicle": "bike"})
        self.assertEqual(next_review["fare"], "₹70")
        self.assertNotEqual(next_review["ticket"], self.ticket)
        self.assertEqual(self.actions, ["list_fares", "quote"])

    async def test_unlisted_vehicle_never_substitutes_auto(self):
        async def device(command, args):
            self.assertEqual(command, "list_fares")
            return {"ok": True, "destination": "Museum", "pickup": "Gate", "fares": {"Auto": "₹100"}}
        self.ride.execute = device
        self.ride.trip_destination = "Museum"
        self.ride.fares = {"Auto": "₹100"}
        menu = self.ride.ask("choose_vehicle")
        self.ride.reply, self.ride.armed = "bike", True
        refreshed = await self.ride.handle("choose_ride_vehicle", {"ticket": menu["ticket"], "vehicle": "bike"})
        self.assertEqual(refreshed["state"], "choose_vehicle")
        self.assertEqual(refreshed["fares"], {"Auto": "₹100"})

    async def test_correction_preserves_pickup_and_invalidates_the_previous_choice(self):
        async def device(command, args):
            self.assertEqual((command, args), ("resume_destination", {"address": "Airport", "editDestination": True}))
            return {"ok": True, "options": ["International Airport · Terminal 2"]}

        self.ride.execute = device
        self.ride.confirmed_pickup = "Park Gate"
        for state in ("choose_destination", "review"):
            old = self.ride.ask(state)["ticket"]
            self.ride.reply = "Nahi, airport hai"
            result = await self.ride.handle("search_destination", {"address": "Airport", "use_current_pickup": True})
            self.assertEqual(result["state"], "choose_destination")
            self.assertEqual(self.ride.confirmed_pickup, "Park Gate")
            self.assertNotEqual(old, result["ticket"])
            self.assertFalse((await self.ride.handle("book_ride", {"ticket": old}))["ok"])

    async def test_stale_displayed_workplace_is_never_offered_for_airport(self):
        async def device(command, args):
            return {"ok": True, "alreadyDisplayed": True, "options": ["Old workspace"]}

        self.ride.execute = device
        self.ride.confirmed_pickup, self.ride.destination_query = "Park Gate", "Airport"
        result = await self.ride.search_drop("resume_destination")
        self.assertFalse(result["ok"])
        self.assertNotIn("options", result)
        self.assertEqual(self.ride.state, "resume_destination")

    async def test_spoken_pickup_resumes_destination_and_checks_pickup_at_fare(self):
        actions = []
        address = "Station · East gate"
        drop = "Museum · Park Road"

        async def device(command, args):
            actions.append(command)
            if command == "search":
                return {"ok": True, "pickupRequired": True}
            if command == "search_pickup":
                self.assertEqual(args["address"], "station")
                return {"ok": True, "options": [address]}
            if command == "select_pickup":
                self.assertEqual(args, {"pickup": address, "options": [address]})
                return {"ok": True}
            if command == "resume_destination":
                self.assertEqual(args["address"], "museum")
                return {"ok": True, "options": [drop]}
            if command == "select":
                return {"ok": True, "products": ["Bike"]}
            self.assertEqual(command, "quote")
            return {"ok": True, **args, "fare": "₹85", "pickup": "Another station"}

        self.ride.execute = device
        self.ride.reply = "get a bike to the museum"
        current = await self.ride.handle("search_destination", {"address": "museum", "vehicle": "Bike"})
        for state, name, args in [
            ("need_pickup", "search_pickup", {"address": "station"}),
            ("choose_pickup", "confirm_pickup", {"number": 1}),
            ("choose_destination", "confirm_destination", {"number": 1}),
        ]:
            self.assertEqual(current["state"], state)
            before = actions.copy()
            params = {"ticket": current["ticket"], **args}
            self.assertFalse((await self.ride.handle(name, params))["ok"])
            self.assertEqual(actions, before)
            self.ride.reply, self.ride.armed = "my choice", True
            current = await self.ride.handle(name, params)
        self.assertFalse(current["ok"])
        self.assertEqual(actions, ["search", "search_pickup", "select_pickup", "resume_destination", "select", "quote"])

    async def test_current_pickup_initial_and_followup_use_only_observed_options(self):
        async def device(command, args):
            self.actions.append((command, args))
            if command == "search":
                return {"ok": True, "pickupRequired": True}
            if command == "locate_pickup":
                return {"ok": True}
            self.assertEqual(command, "search_current_pickup")
            return {"ok": True, "options": ["Park Street · East entrance"]}

        self.ride.execute = device
        for initial in (True, False):
            self.ride.reset()  # Each variant starts a separate ride.
            self.actions.clear()
            self.ride.reply = "मुझे संग्रहालय जाना है"
            result = await self.ride.handle("search_destination", {
                "address": "Museum", "use_current_pickup": initial})
            self.assertEqual(self.actions[0][1].get("forcePickup", False), initial)
            if not initial:
                self.assertEqual(result["state"], "need_pickup")
                args = {"ticket": result["ticket"], "use_current_pickup": True}
                self.assertFalse((await self.ride.handle("search_pickup", args))["ok"])
                self.ride.reply, self.ride.armed = "এখান থেকে নিন", True
                result = await self.ride.handle("search_pickup", args)
            self.assertEqual(result["state"], "choose_pickup")
            self.assertEqual(result["pickup_options"], ["Park Street · East entrance"])
            self.assertEqual(self.actions[1:], [("locate_pickup", {}), ("search_current_pickup", {})])
            self.assertEqual(self.ride.destination_query, "Museum")

    async def test_airport_clarification_while_waiting_for_pickup(self):
        async def device(action, args):
            self.actions.append((action, args))
            if action == "select_pickup":
                return {"ok": True}
            self.assertEqual((action, args), ("resume_destination", {"address": "Bengaluru airport"}))
            return {"ok": True, "options": ["Airport Terminal 1", "Airport Terminal 2"]}

        self.ride.execute = device
        self.ride.destination_query = "Airport"
        initial = self.ride.choices({"ok": True, "options": ["Park Gate"]}, "pickup")
        self.assertEqual(initial["question_to_ask"], "Should Uber pick you up at Park Gate?")
        self.ride.reply, self.ride.armed = "बेंगलुरु एयरपोर्ट", True
        refined = await self.ride.handle("set_ride_destination", {"address": "Bengaluru airport"})
        self.assertEqual(refined["saved_destination"], "Bengaluru airport")
        self.assertEqual(refined["ticket"], initial["ticket"])
        for tool in ("set_ride_destination", "list_ride_fares"):
            retry = await self.ride.handle(tool, {"address": "Unspoken replacement"})
            self.assertEqual(retry, refined)
        selection = {"ticket": initial["ticket"], "number": 1}
        self.assertFalse((await self.ride.handle("confirm_pickup", selection))["ok"])
        self.assertEqual(self.actions, [])
        self.ride.reply, self.ride.armed = "हाँ वहीं से", True
        result = await self.ride.handle("confirm_pickup", selection)
        self.assertEqual(result["options"], ["Airport Terminal 1", "Airport Terminal 2"])
        self.assertEqual([a for a, _ in self.actions], ["select_pickup", "resume_destination"])

    async def test_pickup_confirmation_carries_spoken_dropoff_clarification(self):
        async def device(action, args):
            self.actions.append((action, args))
            if action == "select_pickup":
                self.assertEqual(args["pickup"], "West Gate")
                return {"ok": True}
            self.assertEqual((action, args), ("resume_destination", {"address": "Bengaluru airport"}))
            return {"ok": True, "options": ["Airport Terminal 1"]}

        self.ride.execute = device
        self.ride.destination_query = "Airport"
        menu = self.ride.choices({"ok": True, "options": ["East Gate", "West Gate"]}, "pickup")
        self.assertIn("East Gate or West Gate", menu["question_to_ask"])
        args = {"ticket": menu["ticket"], "number": 2, "destination_clarification": "Bengaluru airport"}
        self.assertFalse((await self.ride.handle("confirm_pickup", args))["ok"])
        self.assertEqual(self.ride.destination_query, "Airport")
        self.ride.reply, self.ride.armed = "West Gate", True
        self.assertEqual((await self.ride.handle("confirm_pickup", args))["state"], "choose_destination")

    async def test_terminal_choice_and_price_in_one_turn(self):
        options = ["Airport · Terminal 1", "Airport · Terminal 2"]

        async def device(action, args):
            self.actions.append(action)
            self.assertEqual(args["destination"], options[1])
            if action == "select":
                return {"ok": True, "canListFares": True}
            self.assertEqual(action, "list_fares")
            return {"ok": True, "destination": options[1], "pickup": "Station", "fares": {"Uber Go": "₹375"}}

        self.ride.execute = device
        for tool in ("confirm_destination", "set_ride_destination"):
            self.actions.clear()
            self.ride.fare_only = False
            menu = self.ride.choices({"ok": True, "options": options}, "destination")
            self.ride.reply, self.ride.armed = "टर्मिनल दो, किराया बताइए", True
            if tool == "confirm_destination":
                self.assertEqual(await self.ride.handle("list_ride_fares", {}), menu)
            args = {"ticket": menu["ticket"], "number": 2, "address": options[1], "fare_only": True}
            result = await self.ride.handle(tool, args)
            self.assertEqual(result["fares"], {"Uber Go": "₹375"})
            self.assertEqual(self.actions, ["select", "list_fares"])
            self.assertTrue(self.ride.fare_only)

    async def test_pickup_only_opens_uber_then_remembers_origin(self):
        async def device(command, args):
            self.actions.append(command)
            if command == "open_ride_app":
                return {"ok": True}
            if command == "search":
                self.assertEqual(args, {"address": "Station", "forcePickup": True})
                return {"ok": True, "pickupRequired": True}
            if command == "locate_pickup":
                return {"ok": True}
            self.assertEqual(command, "search_current_pickup")
            return {"ok": True, "options": ["Market gate"]}

        self.ride.execute = device
        self.ride.reply = "mere ko current location se pick up kijiye"
        result = await self.ride.handle("start_current_pickup", {})
        self.assertEqual(result["state"], "need_destination_from_here")
        self.assertEqual(self.actions, ["open_ride_app"])
        self.ride.reply = "Station"
        result = await self.ride.handle("search_destination", {"address": "Station"})
        self.assertEqual(result["pickup_options"], ["Market gate"])

    async def test_unavailable_location_allows_named_pickup_without_losing_destination(self):
        async def device(command, args):
            if command == "search":
                return {"ok": True, "pickupRequired": True}
            if command == "locate_pickup":
                return {"ok": False, "message": "Phone Location is off."}
            self.assertEqual((command, args), ("search_pickup", {"address": "Park gate"}))
            return {"ok": True, "options": ["Park gate"]}

        self.ride.execute = device
        self.ride.reply = "pick me up here for the museum"
        result = await self.ride.handle("search_destination", {"address": "Museum", "use_current_pickup": True})
        self.assertEqual(result["state"], "need_pickup")
        self.assertIn("off", result["instruction"])
        self.ride.reply, self.ride.armed = "Park gate", True
        result = await self.ride.handle("search_pickup", {"ticket": result["ticket"], "address": "Park gate"})
        self.assertEqual(result["state"], "choose_pickup")
        self.assertEqual(self.ride.destination_query, "Museum")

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

    async def test_unheard_review_repeats_the_actual_price_without_submitting(self):
        self.ride.reply = "yes"
        result = await self.ride.handle("book_ride", {"ticket": self.ticket})
        self.assertFalse(result["ok"])
        self.assertEqual((result["ticket"], result["fare"], result["pickup"]), (self.ticket, "₹100", "P"))
        self.assertFalse(self.ride.armed)
        self.assertFalse(self.ride.reply)
        self.assertFalse(self.store.pending("alice"))
        self.assertEqual(self.actions, [])
