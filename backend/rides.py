"""Authoritative ride conversation. Android returns observations from accessible Uber views."""

import json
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


def error(message, **fields):
    return {"ok": False, "message": message, **fields}


class Ride:
    def __init__(self, device, store, execute):
        self.device, self.store, self.execute = device, store, execute
        self.state = "idle"
        self.ticket = self.reply = self.challenge = ""
        self.prompt_audio = self.armed = False
        self.options = []
        self.vehicle = ""
        self.quote = {}
        self.expires = 0

    def listen(self, content):
        if content.get("interrupted"):
            self.prompt_audio = self.armed = False
        self.reply += content.get("inputTranscription", {}).get("text", "")
        self.reply = self.reply[-1024:]
        for part in content.get("modelTurn", {}).get("parts", []):
            if part.get("inlineData", {}).get("mimeType", "").startswith("audio/"):
                self.prompt_audio = True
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

    async def handle(self, name, args):
        if name == "ride_status":
            return await self.execute("status", {})
        if name == "stop_task":
            self.reset()
            return await self.execute("stop", {})
        if name == "search_destination":
            if self.store.pending(self.device):
                return error(
                    "A prior booking is unresolved. Check Uber before starting another."
                )
            if not self.reply.strip():
                return error("Wait for the rider to speak.")
            address = args.get("address")
            if not isinstance(address, str) or not 2 <= len(address.strip()) <= 220:
                return error("Ask for a more specific address.")
            self.reset()
            self.vehicle = str(args.get("vehicle", "")).strip()
            result = await self.execute("search", {"address": address.strip()})
            if not result.get("ok"):
                return result
            self.options = result["options"]
            return {
                **self.ask("choose_destination"),
                "options": self.options,
                "instruction": "Read the exact options and ask which address the rider means.",
            }
        expected = {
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
        if name == "confirm_destination":
            index = args.get("number")
            if type(index) is not int or not 1 <= index <= len(self.options):
                return error("Ask the rider to identify a listed address.")
            chosen = self.options[index - 1]
            self.reset()
            seen = await self.execute(
                "select", {"destination": chosen, "options": self.options}
            )
            if not seen.get("ok"):
                return seen
            offers = seen["products"]

            def key(p):
                return normalize(p).replace(" ", "").removeprefix("uber")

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
            if seen.get("changedFare"):
                self.quote["fare"] = seen["changedFare"]
                return {
                    **self.ask("review"),
                    **self.quote,
                    "ok": False,
                    "instruction": "The fare changed. Read the new quote and wait for another yes.",
                }
        return seen
