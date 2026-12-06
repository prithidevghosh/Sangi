"""A trusted contact can answer a narrowly worded question without a Sangi account."""
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
import secrets

from fastapi import Depends, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from typing import Literal

Topic = Literal["message", "money", "code", "access"]
QUESTIONS = {
    "message": "Did you send me the message I am checking with you?",
    "money": "Did you send me a message asking me to send money?",
    "code": "Did you send me a message asking for a private code?",
    "access": "Did you send me a message asking for access to my phone?",
}
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
           "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"}


class NewCheck(BaseModel):
    topic: Topic


class Link(BaseModel):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")


class Answer(Link):
    answer: Literal["yes", "no", "unsure"]


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def register_trusted_check(app, authenticate, store):
    @app.post("/v1/trusted-checks", status_code=201)
    def create(body: NewCheck, response: Response, owner=Depends(authenticate)):
        token = secrets.token_urlsafe(32)
        ident = secrets.token_hex(16)
        expires = datetime.now(timezone.utc) + timedelta(minutes=30)
        store.create_check(ident, owner, digest(token), body.topic, expires)
        response.headers.update(HEADERS)
        # The token stays in the URL fragment, outside web-server access logs and referrers.
        return {"id": ident, "link_path": "/trusted-check#" + token,
                "question": QUESTIONS[body.topic], "expires_at": expires.isoformat()}

    @app.get("/v1/trusted-checks/{ident}")
    def status(ident: str, response: Response, owner=Depends(authenticate)):
        row = store.owned_check(ident, owner) if re.fullmatch(r"[a-f0-9]{32}", ident) else None
        if not row:
            raise HTTPException(404, "Check unavailable", headers=HEADERS)
        response.headers.update(HEADERS)
        return {"state": state(row), "question": QUESTIONS[row["topic"]]}

    @app.get("/trusted-check", response_class=HTMLResponse)
    def response_page():
        headers = {**HEADERS, "Content-Security-Policy": "default-src 'none'; script-src 'self'; "
                   "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"}
        return HTMLResponse(Path(__file__).with_name("trusted_check.html").read_text(), headers=headers)

    @app.get("/trusted-check.js")
    def script():
        return Response(Path(__file__).with_name("trusted_check.js").read_text(),
                        media_type="application/javascript", headers=HEADERS)

    @app.post("/public/trusted-check/open")
    def open_link(body: Link, response: Response):
        row = store.linked_check(digest(body.token))
        response.headers.update(HEADERS)
        if not row or state(row) != "waiting":
            raise HTTPException(410, "This link is closed or expired.", headers=HEADERS)
        return {"question": QUESTIONS[row["topic"]]}

    @app.post("/public/trusted-check/answer")
    def answer(body: Answer, response: Response):
        if not store.answer_check(digest(body.token), body.answer, datetime.now(timezone.utc)):
            raise HTTPException(410, "This link is closed or expired.", headers=HEADERS)
        response.headers.update(HEADERS)
        return {"received": True}


def state(row):
    if row["answer"]:
        return row["answer"]
    return "expired" if row["expires"] <= datetime.now(timezone.utc) else "waiting"
