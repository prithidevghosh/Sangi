"""Authoritative ride conversation. Android returns observations from accessible Uber views."""

import json
import re
import secrets
import time
import unicodedata
from pathlib import Path


def normalize(text):
    text = unicodedata.normalize("NFC", text).casefold()
    return " ".join(
        "".join(" " if unicodedata.category(c)[0] in "PZ" else c for c in text).split()
    )


YES = {
    normalize(x)
    for x in json.loads(Path(__file__).with_name("affirmations.json").read_text())
}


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


def error(message, **fields):
    return {"ok": False, "message": message, **fields}


class Ride:
    def __init__(self, device, store, execute):
        self.device, self.store, self.execute = device, store, execute
        self.state = "idle"
        self.ticket = self.reply = self.challenge = ""
        self.prompt_audio = self.armed = False
        self.options = []
        self.destination_query = self.confirmed_pickup = ""
        self.vehicle = ""
        self.quote = {}
        self.expires = 0

    def listen(self, content):
        address_prompt = self.state in {"need_pickup", "choose_pickup", "choose_destination"}
        if content.get("interrupted"):
            self.prompt_audio = False
            if not address_prompt:
                self.armed = False
        self.reply += content.get("inputTranscription", {}).get("text", "")
        self.reply = self.reply[-1024:]
        for part in content.get("modelTurn", {}).get("parts", []):
            if part.get("inlineData", {}).get("mimeType", "").startswith("audio/"):
                self.prompt_audio = True
                if address_prompt:
                    self.armed = True
        if content.get("turnComplete") and self.prompt_audio:
            self.armed = bool(self.ticket)
            self.reply = ""
            self.prompt_audio = False

    def reset(self):
        self.ticket = self.reply = self.challenge = ""
        self.armed = self.prompt_audio = False
        self.state = "idle"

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
        return {
            **self.ask("choose_" + kind),
            "options": self.options,
            "instruction": f"Read the {kind} matches briefly, keeping distinguishing details. Ask which one and wait.",
        }

    def need_pickup(self, instruction):
        return {**self.ask("need_pickup"), "instruction": instruction}

    async def pickup_matches(self, *, current=False, address=""):
        if current:
            location = await self.execute("locate_pickup", {})
            if not location.get("ok"):
                reason = location.get("message") or "Could not locate this phone."
                return self.need_pickup(f"Explain this aloud: {reason} Ask for a nearby landmark or offer to retry.")
            result = await self.execute("search_current_pickup", {})
        else:
            result = await self.execute("search_pickup", {"address": address})
        if result.get("pickupRequired"):
            return self.need_pickup("Uber did not show a clear pickup match. Ask for a nearby landmark.")
        return self.choices(result, "pickup")

    async def search_drop(self, command, current=False):
        args = {"address": self.destination_query}
        if current:
            args["forcePickup"] = True
        result = await self.execute(command, args)
        if result.get("ok") and result.get("pickupRequired"):
            if current:
                return await self.pickup_matches(current=True)
            return self.need_pickup("Ask where to pick the rider up. Wait for their answer, then call search_pickup.")
        if current and result.get("ok"):
            return error("Update Sangi on this phone to use current-location pickup.")
        return self.choices(result, "destination")

    async def handle(self, name, args):
        if name == "ride_status":
            return await self.execute("status", {})
        if name == "stop_task":
            self.reset()
            return await self.execute("stop", {})
        if name in {"start_current_pickup", "search_destination"}:
            if self.store.pending(self.device):
                return error(
                    "A prior booking is unresolved. Check Uber before starting another."
                )
            if not self.reply.strip():
                return error("Wait for the rider to speak.")
            if name == "start_current_pickup":
                opened = await self.execute("open_ride_app", {})
                if not opened.get("ok"):
                    return opened
                return {**self.ask("need_destination_from_here"),
                        "instruction": "Uber is open. Ask where they want to go. Keep the current pickup for their answer."}
            continuing_from_here = self.state == "need_destination_from_here" and time.monotonic() < self.expires
            current = args.get("use_current_pickup", continuing_from_here) is True
            address = args.get("address")
            if not isinstance(address, str) or not 2 <= len(address.strip()) <= 220:
                return error("Ask for a more specific address.")
            self.reset()
            self.vehicle = str(args.get("vehicle", "")).strip()
            self.destination_query = address.strip()
            self.confirmed_pickup = ""
            return await self.search_drop("search", current=current)
        expected = {
            "search_pickup": "choose_pickup" if self.state == "choose_pickup" else "need_pickup",
            "confirm_pickup": "choose_pickup",
            "confirm_destination": "choose_destination",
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
            return error("Wait for a fresh answer after reading the details aloud.")
        heard = normalize(self.reply)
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
            chosen = self.options[index - 1]
            self.reset()
            if name == "confirm_pickup":
                result = await self.execute("select_pickup", {"pickup": chosen, "options": self.options})
                if not result.get("ok"):
                    return result
                self.confirmed_pickup = chosen
                return await self.search_drop("resume_destination")
            seen = await self.execute(
                "select", {"destination": chosen, "options": self.options}
            )
            if not seen.get("ok"):
                return seen
            offers = seen.get("products")
            if not labels(offers, 32):
                return error("Uber did not show identifiable ride options.")

            def key(p):
                product = normalize(p).replace(" ", "").removeprefix("uber")
                return "moto" if product in {"bike", "motorbike", "motorcycle"} else product

            preferred = key(self.vehicle or "Uber Go")
            product = next((p for p in offers if key(p) == preferred), None)
            if not product and not self.vehicle and offers:
                product = offers[0]
            if not product:
                return error("The requested vehicle is unavailable.", available=offers)
            seen = await self.execute(
                "quote", {"vehicle": product, "destination": chosen}
            )
            if not seen.get("ok"):
                return seen
            if (
                seen.get("vehicle") != product
                or seen.get("destination") != chosen
                or not isinstance(seen.get("pickup"), str)
                or not seen["pickup"].strip()
                or (self.confirmed_pickup and normalize(seen["pickup"]) not in {
                    normalize(self.confirmed_pickup), normalize(self.confirmed_pickup.split(" · ")[0])
                })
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
                "instruction": "Read the pickup, destination, vehicle and fare. Wait for a fresh yes.",
            }
        if heard not in YES and not (
            self.challenge
            and heard.isdecimal()
            and int(heard) == self.challenge
            and len(heard) == 2
        ):
            self.challenge = 10 + secrets.randbelow(90)
            return error(
                f"If the rider declined or corrected anything, stop. Otherwise ask for a fresh yes or this confirmation number in their language: {self.challenge}."
            )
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
        return seen
