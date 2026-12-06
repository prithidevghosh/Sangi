"""Authoritative ride conversation. Android returns observations from accessible Uber views."""

import json
import re
import secrets
import time
import unicodedata
from pathlib import Path
from difflib import SequenceMatcher


def normalize(text):
    text = unicodedata.normalize("NFC", text).casefold()
    return " ".join(
        "".join(" " if unicodedata.category(c)[0] in "PZ" else c for c in text).split()
    )


YES = {
    normalize(x)
    for x in json.loads(Path(__file__).with_name("affirmations.json").read_text())
}


# These approve a pickup spot only; they never authorize the initial ride charge.
PICKUP_YES = {normalize(phrase) for phrase in (
    "yes that's the spot", "yes that's correct", "yes that is correct", "yes pick me up there",
    "that's the right pickup", "हाँ यहीं से", "हां यहीं से", "हाँ यही सही है", "हां यही सही है",
    "हाँ यही है", "हां यही है", "हाँ वहीं से", "हाँ यहीं से पिकअप कर लो",
    "haan yahin se", "haan yahin se pickup kar lo",
    "হ্যাঁ এখান থেকেই", "ஆம் இங்கேதான்", "అవును ఇక్కడే", "ಹೌದು ಇಲ್ಲಿಯೇ", "हो इथूनच",
)}


# A short affirmative, an assessment of the displayed spot, and an optional
# instruction to proceed can form one answer. Match the entire reply so a
# condition, a correction, or a different address cannot authorize the tap.
PICKUP_CORRECT = re.compile(
    r"(?:(?:(?:हाँ|हां)(?: जी)?|जी हाँ|जी हां|जी) )?(?:यही |यहीं |बिल्कुल )?सही है"
    r"(?: (?:बुक कर दो|बुक कर दीजिए|बुक कर दीजिये|बुक करो))?"
    r"|(?:(?:haan|han|ha|ji haan)(?: ji)? )?(?:yahi |bilkul )?sahi hai(?: book (?:kar do|karo|kar dijiye))?"
    r"|(?:yes (?:(?:that s|that is|it s|it is) )?|(?:that s|that is|it s|it is) )(?:correct|right)"
    r"(?: (?:please )?book it)?"
)


def valid_fare(value):
    return (
        isinstance(value, str)
        and len(value) <= 24
        and bool(
            re.fullmatch(
                r"(?:₹|INR|Rs\.?)\s*[0-9][0-9,]*(?:\.[0-9]{1,2})?", value, re.I
            )
        )
    )


def labels(value, limit):
    return (
        isinstance(value, list)
        and 0 < len(value) <= limit
        and all(isinstance(v, str) and 0 < len(v.strip()) <= 430 for v in value)
        and len(set(value)) == len(value)
    )


def spoken_places(options, *, pickup=False):
    """Preserve row order and add only enough address detail to distinguish each place."""
    variants = []
    for label in options:
        title, _, address = label.partition(" · ")
        short = re.split(r" \| | - ", title, maxsplit=1)[0].strip() or title
        locality = next((part.strip() for part in address.split(",") if part.strip() and
                         SequenceMatcher(None, normalize(part), normalize(title)).ratio() < 0.85), "")
        names = [short, title]
        if locality:
            local_name = f"{title}, {locality}"
            if pickup:
                names.insert(0, local_name)
            names.append(local_name)
        variants.append(list(dict.fromkeys([*names, label])))
    names = [v[0] for v in variants]
    # Two terminals or branches can share a display name. Expand just those rows.
    for _ in range(max(map(len, variants))):
        keys = [normalize(n) for n in names]
        for i, key in enumerate(keys):
            if keys.count(key) > 1 and len(variants[i]) > 1:
                variants[i].pop(0)
                names[i] = variants[i][0]
    return names


def error(message, **fields):
    return {"ok": False, "message": message, **fields}


BIKE_NAMES = {"bike", "moto", "motorcycle", "motorbike", "बाइक", "मोटो"}
BIKE_LABELS = BIKE_NAMES | {"bikesaver", "motosaver", "bikego"}


def match_product(request, offers):
    if not isinstance(request, str):
        return None

    def key(name):
        return normalize(name).replace(" ", "").removeprefix("uber")

    wanted = key(request)
    if wanted in BIKE_NAMES:
        bikes = [name for name in offers if key(name) in BIKE_LABELS]
        if len(bikes) == 1:
            return bikes[0]
    exact = [name for name in offers if key(name) == wanted]
    if len(exact) == 1:
        return exact[0]
    categories = ({"sedan", "gosedan"},)
    for names in categories:
        if wanted in names:
            matching = [name for name in offers if key(name) in names]
            if len(matching) == 1:
                return matching[0]
    return None


class Ride:
    def __init__(self, device, store, execute):
        self.device, self.store, self.execute = device, store, execute
        self.state = "idle"
        self.ticket = self.reply = ""
        self.prompt_audio = self.armed = False
        self.options = []
        self.pickup_question = {}
        self.destination_query = self.confirmed_pickup = ""
        self.vehicle = ""
        self.fare_only = self.can_list_fares = False
        self.trip_destination = ""
        self.last_drop_ticket = ""
        self.last_drop_expires = 0
        self.fares = {}
        self.quote = {}
        self.final_spot = {}
        self.expires = 0

    def listen(self, content):
        choice_prompt = self.state in {"need_pickup", "choose_pickup", "choose_destination", "choose_vehicle"}
        if content.get("interrupted"):
            self.prompt_audio = False
            if not choice_prompt:
                self.armed = False
        self.reply += content.get("inputTranscription", {}).get("text", "")
        self.reply = self.reply[-1024:]
        for part in content.get("modelTurn", {}).get("parts", []):
            if part.get("inlineData", {}).get("mimeType", "").startswith("audio/"):
                self.prompt_audio = True
                if choice_prompt:
                    self.armed = True
        if content.get("turnComplete") and self.prompt_audio:
            self.armed = bool(self.ticket)
            self.reply = ""
            self.prompt_audio = False

    def reset(self):
        self.ticket = self.reply = ""
        self.armed = self.prompt_audio = False
        self.state = "idle"

    def interrupt(self):
        keep_route = self.can_list_fares and self.state in {"fare_lookup", "choose_vehicle", "review"}
        keep_pickup = self.state == "resume_destination" and bool(self.confirmed_pickup)
        self.reset()
        if keep_pickup:
            self.state = "resume_destination"
        if keep_route:
            self.state = "fare_lookup"
        return keep_route

    def ask(self, state):
        self.reset()
        self.state = state
        self.ticket = secrets.token_urlsafe(18)
        self.expires = time.monotonic() + 90
        return {"ok": True, "state": state, "ticket": self.ticket}

    def choices(self, result, kind):
        if not result.get("ok"):
            return result
        if not labels(result.get("options"), 4):
            return error("Uber did not show a clear list of addresses.")
        self.options = result["options"]
        self.ask("choose_" + kind)
        return self.pending_pickup() if kind == "pickup" else self.pending_destination()

    def pending_destination(self):
        if time.monotonic() >= self.expires:
            self.ask("choose_destination")
        return {
            "ok": True, "state": self.state, "ticket": self.ticket, "options": self.options,
            "spoken_options": spoken_places(self.options),
            "instruction": "Start directly with the first short place name from spoken_options. When there are several, "
                           "give ALL the options in their original order. For repeated titles, number each choice and say its distinct locality. "
                           "A shared name cannot identify the row. Ask for its number or locality. "
                           "For example: 'Terminal Two. Or Terminal One?' Use the actual labels. Full options are available for clarification. When the rider names "
                           "a listed option, call confirm_destination with its number. If they also "
                           "ask the price, set fare_only true on that same call.",
        }

    def pending_pickup(self):
        if time.monotonic() >= self.expires:
            self.ask("choose_pickup")
        short = spoken_places(self.options, pickup=True)
        if len(short) == 1:
            question = f"Should Uber pick you up at {short[0]}?"
        else:
            question = "Where should Uber pick you up? " + " or ".join(short) + "?"
        return {
            "ok": True, "state": "choose_pickup", "ticket": self.ticket,
            "spoken_options": short, "pickup_options": self.options, "saved_destination": self.destination_query,
            "destination_search": "waiting_for_pickup_confirmation",
            "question_to_ask": question,
            "instruction": "Ask question_to_ask aloud now in the rider’s language. These are pickup addresses. "
                           "Wait for their answer. Only then confirm the pickup they chose.",
        }

    def need_pickup(self, instruction, question=None):
        self.pickup_question = {**self.ask("need_pickup"), "instruction": instruction,
                                "saved_destination": self.destination_query}
        if question:
            self.pickup_question["question_to_ask"] = question
        return self.pickup_question

    async def pickup_matches(self, *, current=False, address=""):
        self.state = "pickup_lookup"
        if current:
            location = await self.execute("locate_pickup", {})
            if not location.get("ok"):
                reason = location.get("message") or "Could not locate this phone."
                return self.need_pickup(f"Explain this aloud: {reason} Ask for a nearby landmark or offer to retry.")
            result = await self.execute("search_current_pickup", {})
        else:
            result = await self.execute("search_pickup", {"address": address})
        if result.get("pickupRequired"):
            if result.get("waitingFor") in {"trip_planner", "pickup_editor", "leave_previous_pickup_pin", "uber_window"}:
                question = "I couldn't open Uber’s pickup field. Shall I try opening it again?"
            elif current:
                question = "I found your phone’s location, but Uber didn’t show a matching pickup. What nearby landmark should I use?"
            else:
                question = "Uber didn’t show a matching pickup. What other nearby landmark should I try?"
            return self.need_pickup("This search has finished. Ask question_to_ask in the rider’s language. "
                                    "Keep the saved destination.", question)
        return self.choices(result, "pickup")

    async def search_drop(self, command, current=False, edit=False, rider_reports_no_ride=False):
        if command == "resume_destination":
            self.state = "resume_destination"
        args = {"address": self.destination_query}
        if rider_reports_no_ride:
            args["riderReportsNoRide"] = True
        if edit:
            args["editDestination"] = True
        if current:
            args["forcePickup"] = True
        result = await self.execute(command, args)
        if result.get("ok") and result.get("pickupRequired"):
            if current:
                return await self.pickup_matches(current=True)
            return self.need_pickup("Ask where to pick the rider up. Wait for their answer, then call search_pickup.")
        if current and result.get("ok"):
            return error("Update Sangi on this phone to use current-location pickup.")
        if result.get("alreadyDisplayed"):
            # Older phone builds may return the open trip even when the request changed.
            options = result.get("options")
            if edit or not labels(options, 1) or normalize(self.destination_query) not in {
                normalize(options[0]), normalize(options[0].split(" · ", 1)[0])
            }:
                return error("The Uber screen still shows the previous drop-off. Open the drop-off editor to search for the requested destination.")
        choices = self.choices(result, "destination")
        if choices.get("ok") and result.get("alreadyDisplayed"):
            choices["instruction"] = "Uber already shows this drop-off. Read it aloud and ask if it is the destination they want before checking fares."
        return choices

    async def read_fares(self):
        self.reset()  # A price inquiry invalidates any earlier booking approval.
        self.fares = {}
        self.state = "fare_lookup"
        seen = await self.execute("list_fares", {"destination": self.trip_destination})
        if not seen.get("ok"):
            return seen
        fares = seen.get("fares")
        pickup = seen.get("pickup")
        if not isinstance(fares, dict) or not labels(list(fares), 64) or not all(valid_fare(f) for f in fares.values()):
            return error("Uber did not show readable prices.")
        if (seen.get("displayOnly") is True or seen.get("destination") != self.trip_destination
                or not isinstance(pickup, str) or not pickup.strip() or not self.matches_pickup(pickup)):
            return {"ok": True, "state": "fare_lookup", "fares": fares, "displayOnly": True,
                    "instruction": "Read the visible prices now. Uber has not identified the exact route for these prices. "
                                   "To book, reopen the destination search and confirm the specific row first."}
        self.fares = fares
        return {**self.ask("choose_vehicle"), "fares": fares, "pickup": pickup,
                "destination": self.trip_destination,
                "instruction": "Start with the requested Uber labels and exact amounts including paise. Skip the route recap. If they asked for all prices, read them all. For a missing option, say its price was not visible for this trip. If the rider names a ride to book, call choose_ride_vehicle with its exact label for a verified quote. Wait to ask for booking confirmation until state is review."}

    def matches_pickup(self, pickup):
        def street(label):
            return re.sub(r"\brd\b", "road", normalize(label))
        return not self.confirmed_pickup or street(pickup) in {
            street(self.confirmed_pickup), street(self.confirmed_pickup.split(" · ")[0])
        }

    async def review_product(self, product):
        seen = await self.execute(
            "quote", {"vehicle": product, "destination": self.trip_destination}
        )
        if not seen.get("ok"):
            return seen
        if (
            seen.get("vehicle") != product
            or seen.get("destination") != self.trip_destination
            or not isinstance(seen.get("pickup"), str)
            or not seen["pickup"].strip()
            or not self.matches_pickup(seen["pickup"])
            or not valid_fare(seen.get("fare"))
        ):
            return error(
                "Could not verify the entire quote. Review the trip again."
            )
        self.quote = {
            k: seen[k] for k in ("pickup", "destination", "vehicle", "fare")
        }
        return {
            **self.ask("review"),
            **self.quote,
            "instruction": self.review_instruction(),
        }

    def review_instruction(self):
        if self.confirmed_pickup and self.trip_destination == self.quote.get("destination"):
            return ("Pickup and drop were already confirmed. Start with the vehicle name as its own short "
                    "phrase, then give the exact rupees and paise and ask one short question: book it? "
                    "Wait for a fresh answer.")
        return ("Give the short pickup and drop, then ask whether to book this vehicle at the exact "
                "fare including paise. Wait for a fresh answer.")

    def final_pickup_prompt(self):
        if self.state != "final_pickup" or time.monotonic() >= self.expires:
            self.ask("final_pickup")
        address, pin = self.final_spot["pickup"], self.final_spot["pin"]
        question = (f"Pickup at {address}, with the map marker on {pin}. Is that right?"
                    if pin else f"Should the driver meet you at {address}?")
        return {"ok": True, "state": self.state, "ticket": self.ticket, "pickup": address, "pin": pin,
                "question_to_ask": question,
                "instruction": "Ask this pickup question now in the rider's language, including both locations "
                               "if present. The ride still needs this approval. Wait for a fresh yes, then "
                               "call confirm_pickup_spot with this ticket. If declined, stop."}

    def booking_result(self, seen):
        if seen.get("state") != "final_pickup" or not seen.get("ok"):
            return seen
        for key, limit in (("spotId", 100), ("pickup", 430), ("pin", 430)):
            value = seen.get(key)
            if not isinstance(value, str) or len(value) > limit or (key != "pin" and not value.strip()):
                return error("I couldn’t verify Uber’s pickup spot. Please check its screen.", state="UNCERTAIN")
        self.final_spot = {k: seen[k] for k in ("spotId", "pickup", "pin")}
        self.ask("final_pickup")
        return self.final_pickup_prompt()

    def approves_payment(self, name, answer):
        heard = normalize(answer)
        if name == "confirm_pickup_spot":
            if any(mark in answer for mark in ("?", "？", "؟")):
                return False
            return (heard in YES or re.sub(r"^हां(?= |$)", "हाँ", heard) in PICKUP_YES
                    or PICKUP_CORRECT.fullmatch(heard) is not None)
        if heard in YES:
            return True
        if name != "book_ride":
            return False
        # Treat a named imperative as approval only for the vehicle just reviewed.
        # Match the entire utterance so a question, negation or correction cannot pay.
        # Keep a polite affirmative and its imperative composable. Strip only an
        # initial acknowledgement, then check the *whole* remaining instruction.
        heard = re.sub(r"^(?:(?:हाँ|हां)(?: जी)?|जी (?:हाँ|हां)|(?:haan|han)(?: ji)?|yes) ", "", heard)
        if heard in YES or heard in {"book kar do", "book kar dijiye", "बुक कर दीजिए", "बुक कर दीजिये"}:
            return True
        match = re.fullmatch(r"(?:please )?book (?:the |an? )?(.+?)(?: please)?", heard)
        if not match:
            match = re.fullmatch(r"(?:अरे )?(?:बुक (?:कीजिए|कर दो)) (.+?)(?: भाई)?", heard)
        if not match:
            match = re.fullmatch(r"(.+?) (?:book (?:kar do|karo)|बुक (?:कीजिए|कर दो))(?: bas| बस| भाई)?", heard)
        if not match:
            return False
        name_spoken = {"बाइक सेवर": "bike saver", "ऑटो": "auto", "उबर एक्सएल": "UberXL",
                       "ऊबर एक्सएल": "UberXL", "उबर एक्स एल": "UberXL", "ऊबर एक्स एल": "UberXL"}.get(match[1], match[1])
        vehicle = self.quote["vehicle"]
        return match_product(name_spoken, self.fares or [vehicle]) == vehicle

    def correcting_drop(self, name, args):
        number = args.get("number")
        return (name == "confirm_destination" and self.state in {"fare_lookup", "choose_vehicle", "review"}
                and bool(self.last_drop_ticket) and args.get("ticket") == self.last_drop_ticket
                and time.monotonic() < self.last_drop_expires and bool(self.reply.strip())
                and type(number) is int and 1 <= number <= len(self.options)
                and self.trip_destination in self.options and self.options[number - 1] != self.trip_destination)

    async def change_drop_choice(self, args):
        wanted = self.options[args["number"] - 1]
        heard = self.reply
        self.last_drop_ticket = ""
        self.reset()
        self.trip_destination, self.fares, self.quote, self.can_list_fares = "", {}, {}, False
        fresh = await self.search_drop("resume_destination" if self.confirmed_pickup else "search", edit=True)
        if fresh.get("state") != "choose_destination" or wanted not in self.options:
            return fresh
        # The rider chose this exact full address. Re-read the list and map its new position.
        self.armed, self.reply = True, heard
        return await self.handle("confirm_destination", {**args, "ticket": self.ticket,
                                                        "number": self.options.index(wanted) + 1})

    async def read_status(self):
        if self.state == "need_pickup" and self.pickup_question:
            if time.monotonic() >= self.expires:
                return self.need_pickup(self.pickup_question["instruction"], self.pickup_question.get("question_to_ask"))
            return self.pickup_question
        seen = await self.execute("status", {"openUber": True} if self.state == "idle" else {})
        pending = self.store.pending(self.device) or seen.get("localPending") is True
        if (self.state == "review" and seen.get("ok") is not False and not pending
                and str(seen.get("state", "")).lower() == "review"):
            return {**self.ask("review"), **self.quote, "booking_status": "not_requested",
                    "message": "Uber is showing the quote. I haven’t requested this ride.",
                    "instruction": "Read this quote and ask whether to book it."}
        if seen.get("ok") is True and seen.get("state") in {
                "searching_driver", "driver_assigned", "trip_cancelled", "trip_ended"}:
            return seen
        # A reservation precedes the tap. Neither it nor an old UI message proves dispatch.
        last = seen.get("lastRideState")
        if not pending and last == "quote_only":
            return {"ok": True, "state": "quote_only", "booking_status": "not_requested",
                    "message": "Sangi last checked a fare and did not request that ride."}
        history = {
            "searching_driver": "Uber was looking for a driver",
            "driver_assigned": "Uber showed an assigned driver",
            "trip_ended": "Uber showed a completed trip",
            "trip_cancelled": "Uber showed a cancelled trip",
        }
        at = seen.get("lastRideAt")
        if last in history and type(at) is int and at > 0:
            age = (int(time.time() * 1000) - at) // 60000
            when = f" ({age} minutes ago)" if age >= 0 else ""
            return {"ok": True, "state": "last_observed",
                    "message": f"At the last check{when}, {history[last]}. The current ride status is unverified."}
        if pending:
            return {"ok": False, "state": "UNCERTAIN",
                    "message": "Sangi began a booking attempt. I cannot verify whether Uber received it."}
        return {"ok": False, "state": "unknown_ride_status",
                "message": "I cannot verify the ride from Uber or a saved Sangi booking record."}

    async def handle(self, name, args):
        if self.correcting_drop(name, args):
            return await self.change_drop_choice(args)
        starting = name in {"start_current_pickup", "set_ride_destination", "search_destination"}
        reports_no_ride = args.get("previous_ride_inactive") is True and bool(self.reply.strip())
        if self.state == "final_pickup" and starting and reports_no_ride:
            self.ticket = ""
            self.state = "idle"
            self.armed = self.prompt_audio = False
        if self.state == "final_pickup" and name != "stop_task":
            if (name not in {"confirm_pickup_spot", "book_ride", "confirm_pickup"}
                    or args.get("ticket") != self.ticket or time.monotonic() >= self.expires):
                return self.final_pickup_prompt()
            name = "confirm_pickup_spot"
        if name == "list_ride_fares":
            if self.state in {"choose_pickup", "choose_destination"}:
                kind = self.state.removeprefix("choose_")
                self.fare_only = True
                if kind == "pickup":
                    return self.pending_pickup()
                return self.pending_destination()
            if self.state == "resume_destination":
                self.fare_only = True
                return await self.search_drop("resume_destination")
            if self.state not in {"choose_vehicle", "review", "fare_lookup"} or not self.can_list_fares:
                return error("Ask for a destination and search it with fare_only enabled to check this trip’s fares.")
            return await self.read_fares()
        if name == "ride_status":
            return await self.read_status()
        if name == "stop_task":
            self.reset()
            return await self.execute("stop", {})
        if starting:
            if not self.reply.strip():
                if self.state == "choose_pickup":
                    return self.pending_pickup()
                return error("Wait for the rider to speak.")
            if name == "start_current_pickup" and self.state == "choose_pickup":
                return self.pending_pickup()
            if name == "start_current_pickup" and self.state == "need_pickup" and self.destination_query:
                # The destination is already known; this utterance answers the pickup question.
                return await self.pickup_matches(current=True)
            previous = self.store.operation(self.device)
            recovery_args = {"riderReportsNoRide": True} if reports_no_ride else {}
            if previous:
                observed = await self.execute("prepare_new_ride", recovery_args)
                if not observed.get("ok") or observed.get("state") != "new_ride_ready":
                    return observed if not observed.get("ok") else error("I couldn’t read Uber’s trip screen.")
                if not self.store.release(self.device, previous):
                    return error("The trip changed while Uber was opening. Please try again.")
            if name == "start_current_pickup":
                opened = await self.execute("open_ride_app", recovery_args)
                if not opened.get("ok"):
                    return opened
                return {**self.ask("need_destination_from_here"),
                        "instruction": "Uber is open. Ask where they want to go. Keep the current pickup for their answer."}
            continuing_from_here = self.state == "need_destination_from_here" and time.monotonic() < self.expires
            current = args.get("use_current_pickup", continuing_from_here) is True
            address = args.get("address")
            if not isinstance(address, str) or not 2 <= len(address.strip()) <= 220:
                return error("Ask for a more specific address.")
            if self.state in {"need_pickup", "choose_pickup"}:
                # A more specific destination can arrive while a pickup question is pending.
                self.destination_query = address.strip()
                self.fare_only = self.fare_only or args.get("fare_only") is True
                if self.state == "choose_pickup":
                    # This utterance specified a drop-off and cannot also select a pickup.
                    self.reply = ""
                    self.armed = self.prompt_audio = False
                    return self.pending_pickup()
                if current:
                    return await self.pickup_matches(current=True)
                return self.need_pickup("The destination has been updated. Ask where to pick the rider up.")
            if self.state == "choose_destination" and args.get("fare_only") is True:
                # A price request for an exact dropdown result can use the existing
                # picker. Reopening the editor would discard the rider's choice.
                matches = [i for i, label in enumerate(self.options, 1) if normalize(label) == normalize(address)]
                if len(matches) == 1:
                    return await self.handle("confirm_destination", {
                        "number": matches[0], "ticket": self.ticket, "fare_only": True,
                    })
            if self.confirmed_pickup and self.state in {
                "resume_destination", "choose_destination", "fare_lookup", "choose_vehicle", "review"
            }:
                self.reset()
                self.destination_query = address.strip()
                self.fare_only = self.fare_only or args.get("fare_only") is True
                self.trip_destination = ""
                self.fares = {}
                self.quote = {}
                self.can_list_fares = False
                if args.get("vehicle"):
                    self.vehicle = str(args["vehicle"]).strip()
                return await self.search_drop("resume_destination", edit=True)
            self.reset()
            self.fare_only = args.get("fare_only") is True
            self.vehicle = str(args.get("vehicle", "")).strip()
            self.destination_query = address.strip()
            self.confirmed_pickup = ""
            return await self.search_drop("search", current=current, rider_reports_no_ride=reports_no_ride)
        if name == "book_ride" and self.state == "choose_vehicle":
            # "Book Uber Go" after a fare list selects a vehicle. Only a separate
            # answer after the verified review can submit a ride.
            if args.get("ticket") != self.ticket or time.monotonic() >= self.expires:
                return error("That booking approval expired. Ask the rider to choose a vehicle again.")
            product = match_product(args.get("vehicle"), self.fares)
            if not args.get("vehicle") and len(self.fares) == 1:
                product = next(iter(self.fares))
            if product:
                return await self.handle("choose_ride_vehicle", {**args, "vehicle": product})
            return {
                "ok": True, "state": self.state, "ticket": self.ticket,
                "available": list(self.fares),
                "instruction": "If the rider named a listed vehicle in their last answer, call "
                               "choose_ride_vehicle now with its exact label and this ticket. Otherwise ask "
                               "which vehicle to book. Only the quote tool can provide a booking review.",
            }
        if name == "book_ride" and self.state == "review" and args.get("ticket") != self.ticket:
            return {**self.ask("review"), **self.quote,
                    "instruction": "Read this current quote and ask for a fresh yes before using this ticket."}
        expected = {
            "search_pickup": "choose_pickup" if self.state == "choose_pickup" else "need_pickup",
            "confirm_pickup": "choose_pickup",
            "confirm_destination": "choose_destination",
            "confirm_pickup_spot": "final_pickup",
            "choose_ride_vehicle": "review" if self.state == "review" else "choose_vehicle",
            "book_ride": "review",
        }.get(name)
        if (
            not expected
            or self.state != expected
            or args.get("ticket") != self.ticket
            or time.monotonic() >= self.expires
        ):
            return error("Start a fresh review. This decision is no longer valid.")
        if not self.armed or not self.reply.strip():
            if self.state == "final_pickup":
                return {**self.final_pickup_prompt(), "ok": False,
                        "message": "Read the pickup question again and wait for a fresh answer."}
            if not self.armed and self.state == "review" and self.quote:
                self.reply = ""
                return {"ok": False, "state": "review", "ticket": self.ticket, **self.quote,
                        "instruction": "No request has been sent. " + self.review_instruction()}
            if not self.armed and self.state == "choose_vehicle" and self.fares:
                self.reply = ""
                return {"ok": False, "state": self.state, "ticket": self.ticket, "fares": self.fares,
                        "pickup": self.confirmed_pickup, "destination": self.trip_destination,
                        "instruction": "Read the visible fares and ask which vehicle the rider wants. "
                                       "Wait for the rider to speak before using another tool."}
            return error("Wait for a fresh answer after reading the details aloud.")
        rider_answer = self.reply
        heard = normalize(rider_answer)
        if heard in {
            "no",
            "no stop",
            "stop",
            "cancel",
            "no thanks",
            "नहीं",
            "नही",
            "मत करो",
            "না",
            "نہیں",
            "இல்லை",
            "వద్దు",
        }:
            self.reset()
            await self.execute("stop", {})
            return error("The rider declined. Stop the request.")
        self.reply = ""
        self.armed = False
        if name == "choose_ride_vehicle":
            if self.state == "review":
                if not self.can_list_fares:
                    self.reset()
                    return error("Update Sangi on this phone to switch vehicles for this trip.")
                menu = await self.read_fares()
                if not menu.get("ok"):
                    return menu
            product = match_product(args.get("vehicle"), self.fares)
            if not product:
                return await self.read_fares()
            self.reset()
            return await self.review_product(product)
        if name == "search_pickup":
            if args.get("use_current_pickup") is True:
                return await self.pickup_matches(current=True)
            address = args.get("address")
            if not isinstance(address, str) or not 2 <= len(address.strip()) <= 220:
                return error("Ask for a more specific pickup.")
            return await self.pickup_matches(address=address.strip())
        if name in {"confirm_pickup", "confirm_destination"}:
            index = args.get("number")
            if type(index) is not int or not 1 <= index <= len(self.options):
                return error("Ask the rider to identify a listed address.")
            if name == "confirm_pickup":
                clarification = args.get("destination_clarification", "")
                if not isinstance(clarification, str) or (clarification and not 2 <= len(clarification.strip()) <= 220):
                    return error("Ask the rider to repeat the destination.")
                if clarification:
                    self.destination_query = clarification.strip()
            chosen = self.options[index - 1]
            title = normalize(chosen.split(" · ", 1)[0])
            if (name == "confirm_destination" and sum(normalize(row.split(" · ", 1)[0]) == title
                                                       for row in self.options) > 1
                    and (heard == title or args.get("shared_name_only") is True)):
                return {**self.pending_destination(), "instruction": "That name matches multiple rows. "
                        "Briefly number each matching row using its original number and distinct locality. "
                        "Ask which one, and wait. Use their explicit number or locality."}
            self.reset()
            if name == "confirm_pickup":
                result = await self.execute("select_pickup", {"pickup": chosen, "options": self.options})
                if not result.get("ok"):
                    return result
                self.confirmed_pickup = chosen
                return await self.search_drop("resume_destination")
            self.last_drop_ticket, self.last_drop_expires = args["ticket"], self.expires
            self.fare_only = self.fare_only or args.get("fare_only") is True
            seen = await self.execute(
                "select", {"destination": chosen, "options": self.options, "readFaresAfterSelect": True}
            )
            if not seen.get("ok"):
                return seen
            offers = seen.get("products")
            if seen.get("canListFares") is not True and not labels(offers, 32):
                return error("Uber did not show identifiable ride options.")

            self.trip_destination = chosen
            self.can_list_fares = seen.get("canListFares") is True
            self.fares = {}
            if self.can_list_fares:
                menu = await self.read_fares()
                if not menu.get("ok") or self.fare_only:
                    return menu
                offers = list(self.fares)
            elif self.fare_only:
                return error("Update Sangi on this phone to compare live fares.")
            product = match_product(self.vehicle or "Uber Go", offers)
            if product:
                return await self.review_product(product)
            if self.can_list_fares:
                return menu
            return error("I could not verify the requested vehicle on this Uber screen.", available=offers)
        if not self.approves_payment(name, rider_answer):
            if name == "confirm_pickup_spot":
                return {**self.final_pickup_prompt(), "ok": False,
                        "message": "I couldn’t tell whether that pickup spot is right.",
                        "instruction": "The final pickup has not been tapped. Say what was unclear and ask for a "
                                       "simple yes or no about the displayed spot in the rider’s language."}
            return {**self.ask("review"), **self.quote, "ok": False, "booking_status": "not_requested",
                    "message": "I haven’t requested this ride.",
                    "instruction": "Explain briefly that the booking answer was unclear. Ask whether to book this vehicle at this fare, and invite a simple yes or no in the rider’s language."}
        if name == "confirm_pickup_spot":
            self.reset()
            # The first tap already holds the booking reservation. Never issue submit again.
            seen = await self.execute("confirm_pickup_spot", {"spotId": self.final_spot["spotId"]})
            return self.booking_result(seen)
        operation = self.ticket
        self.reset()
        if not self.store.reserve(self.device, operation):
            return error("A prior booking is unresolved.")
        seen = await self.execute("submit", self.quote)
        if seen.get("noTap") is True:
            self.store.release(self.device, operation)
            if valid_fare(seen.get("changedFare")):
                self.quote["fare"] = seen["changedFare"]
                return {
                    **self.ask("review"),
                    **self.quote,
                    "ok": False,
                    "instruction": "The fare changed. Read the new quote and wait for another yes.",
                }
        return self.booking_result(seen)
