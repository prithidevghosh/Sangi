"""Authenticated session endpoints for one local server process."""

import asyncio
import hashlib
import secrets
import time
from uuid import uuid4
from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import BaseModel
from websockets.exceptions import WebSocketException
from .store import BookingStore
from .voice import GOOGLE, VoiceSession


class Reconciliation(BaseModel):
    checked_uber: bool
    operation: str


def create_app(*, devices, read_key, db, upstream=GOOGLE):
    app = FastAPI(title="Sanghi voice and rides", version="1.0")
    store = BookingStore(db)
    sessions = {}

    def device(authorization: str = Header(default="")):
        raw = authorization.removeprefix("Bearer ")
        identity = (
            devices.get(hashlib.sha256(raw.encode()).hexdigest())
            if raw != authorization
            else None
        )
        if not identity:
            raise HTTPException(401, "Invalid device credential")
        return identity

    def prune():
        for ident, s in list(sessions.items()):
            if not s["active"] and s["expires"] <= time.monotonic():
                sessions.pop(ident)

    @app.get("/healthz")
    async def health():
        return {"status": "ok"}

    @app.get("/v1/ride")
    async def ride_state(owner: str = Depends(device)):
        return {"pending_operation": store.operation(owner)}

    @app.post("/v1/ride/reconcile")
    async def reconcile(body: Reconciliation, owner: str = Depends(device)):
        if not body.checked_uber or any(
            s["owner"] == owner and s["active"] for s in sessions.values()
        ):
            raise HTTPException(409, "End the voice session and check Uber first")
        if store.operation(owner) != body.operation:
            raise HTTPException(409, "Booking checkpoint changed")
        store.release(owner, body.operation)
        return {"cleared": True}

    @app.post("/v1/voice/sessions", status_code=201)
    async def create(owner: str = Depends(device)):
        prune()
        if not read_key():
            raise HTTPException(503, "Voice provider is not configured")
        if any(s["owner"] == owner for s in sessions.values()):
            raise HTTPException(409, "Voice session already open")
        ident, token = str(uuid4()), secrets.token_urlsafe(32)
        sessions[ident] = {
            "owner": owner,
            "token": token,
            "expires": time.monotonic() + 30,
            "active": False,
        }
        return {"id": ident, "stream_token": token, "expires_in": 30}

    @app.delete("/v1/voice/sessions/{ident}", status_code=204)
    async def close(ident: str, owner: str = Depends(device)):
        s = sessions.get(ident)
        if not s or s["owner"] != owner:
            raise HTTPException(404)
        if s["active"]:
            s["task"].cancel()
        else:
            sessions.pop(ident)

    @app.websocket("/v1/voice/sessions/{ident}/stream")
    async def stream(ws: WebSocket, ident: str):
        prune()
        s = sessions.get(ident)
        if (
            not s
            or s["active"]
            or not secrets.compare_digest(
                ws.headers.get("authorization", ""), "Bearer " + s["token"]
            )
        ):
            await ws.close(code=1008)
            return
        s.update(active=True, token="", task=asyncio.current_task())
        try:
            await ws.accept()
            await VoiceSession(ws, upstream, read_key(), s["owner"], store).run()
        except (
            WebSocketException,
            WebSocketDisconnect,
            ValueError,
            KeyError,
            OSError,
            RuntimeError,
            TimeoutError,
        ):
            # Provider messages may contain personal data. Do not relay or log them.
            pass
        finally:
            sessions.pop(ident, None)
            try:
                await ws.close(code=1000)
            except (RuntimeError, WebSocketDisconnect):
                pass

    return app
