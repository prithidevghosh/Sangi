"""Bridge device audio to Gemini. Only the server may issue ride commands."""

import asyncio
import base64
import json
import uuid
from pathlib import Path
from websockets.asyncio.client import connect
from .information import current_date, current_weather
from .rides import Ride, error

SETUP = json.loads(Path(__file__).with_name("gemini_setup.json").read_text())


class VoiceSession:
    def __init__(self, phone, provider, token, model, device, store):
        self.phone, self.provider, self.token = phone, provider, token
        self.model = model
        self.ride = Ride(device, store, self.command)
        self.pending = {}
        self.completed = {}
        self.worker = None
        self.ready = False

    async def command(self, name, args):
        ident = str(uuid.uuid4())
        result = asyncio.get_running_loop().create_future()
        self.pending[ident] = result
        try:
            await self.phone.send_json(
                {"type": "command", "id": ident, "action": name, "args": args}
            )
            return await asyncio.wait_for(result, 24)
        finally:
            self.pending.pop(ident, None)

    async def call(self, fc):
        ident, name = fc["id"], fc["name"]
        try:
            args = fc.get("args", {})
            if name in ("get_current_date", "get_current_weather"):
                self.ride.reset()
                if name == "get_current_date":
                    reply = current_date(args.get("timezone", "Asia/Kolkata"))
                else:
                    reply = await current_weather(args.get("city"), args.get("country_code"), args.get("region"))
            else:
                reply = await self.ride.handle(name, args)
        except (TimeoutError, KeyError, TypeError, ValueError):
            self.ride.reset()
            reply = error(
                "The phone could not verify the action. Check Uber before trying again."
            )
        self.completed[ident] = reply
        if len(self.completed) > 128:
            self.completed.pop(next(iter(self.completed)))
        await self.respond(ident, name, reply)

    async def respond(self, ident, name, result):
        await self.google.send(
            json.dumps(
                {
                    "toolResponse": {
                        "functionResponses": [
                            {"id": ident, "name": name, "response": result}
                        ]
                    }
                }
            )
        )

    async def from_google(self):
        async for raw in self.google:
            msg = json.loads(raw)
            if "error" in msg:
                raise RuntimeError("provider_error")
            if "setupComplete" in msg:
                self.ready = True
                await self.phone.send_json({"type": "ready"})
            content = msg.get("serverContent", {})
            self.ride.listen(content)
            if content.get("inputTranscription"):
                await self.phone.send_json({"type": "activity"})
            if content.get("interrupted"):
                await self.phone.send_json({"type": "interrupt"})
            for part in content.get("modelTurn", {}).get("parts", []):
                blob = part.get("inlineData", {})
                if blob.get("mimeType", "").startswith("audio/"):
                    await self.phone.send_json({"type": "audio", "data": blob["data"]})
            if "toolCallCancellation" in msg:
                if self.worker:
                    self.worker.cancel()
                self.ride.reset()
                await self.phone.send_json({"type": "cancel"})
            for fc in msg.get("toolCall", {}).get("functionCalls", []):
                ident, name = fc["id"], fc["name"]
                if ident in self.completed:
                    await self.respond(ident, name, self.completed[ident])
                elif self.worker and not self.worker.done():
                    if self.worker.get_name() != ident:
                        await self.respond(
                            ident, name, error("Wait for the current action.")
                        )
                else:
                    if self.worker and not self.worker.cancelled():
                        self.worker.result()
                    self.worker = asyncio.create_task(self.call(fc), name=ident)

    async def from_phone(self):
        at_start = True
        while True:
            msg = await self.phone.receive_json()
            if not isinstance(msg, dict):
                raise ValueError("invalid envelope")
            if msg.get("type") == "greet" and self.ready and at_start:
                at_start = False
                await self.google.send(json.dumps({"clientContent": {
                    "turns": [{"role": "user", "parts": [{"text":
                        "Open this conversation with a short Namaste and let me know you are listening."
                    }]}], "turnComplete": True
                }}))
            elif msg.get("type") == "audio" and self.ready:
                at_start = False
                data = msg["data"]
                if not isinstance(data, str) or not 0 < len(data) <= 16384:
                    raise ValueError("audio size")
                base64.b64decode(data, validate=True)
                await self.google.send(
                    json.dumps(
                        {
                            "realtimeInput": {
                                "audio": {
                                    "mimeType": "audio/pcm;rate=16000",
                                    "data": data,
                                }
                            }
                        }
                    )
                )
            elif msg.get("type") == "result":
                result = self.pending.get(msg.get("id"))
                if result and not result.done() and isinstance(msg.get("result"), dict):
                    result.set_result(msg["result"])
            else:
                raise ValueError("unknown message")

    async def run(self):
        async with connect(
            self.provider,
            additional_headers={"Authorization": f"Bearer {self.token}"},
            open_timeout=12,
            proxy=None,
            max_size=4_000_000,
        ) as self.google:
            await self.google.send(
                json.dumps({"setup": {**SETUP["setup"], "model": self.model}})
            )
            pumps = [
                asyncio.create_task(self.from_phone()),
                asyncio.create_task(self.from_google()),
            ]
            try:
                done, _ = await asyncio.wait(
                    pumps, return_when=asyncio.FIRST_COMPLETED, timeout=900
                )
                for task in done:
                    task.result()
            finally:
                if self.worker:
                    pumps.append(self.worker)
                for task in pumps:
                    task.cancel()
                await asyncio.gather(*pumps, return_exceptions=True)
