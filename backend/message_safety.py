"""Evaluate non-identifying observations. Shared SMS bodies never reach this API."""
import json
from enum import Enum
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, ValidationError

POLICY = json.loads(Path(__file__).with_name("message_policy.json").read_text())
SIGNALS = [rule["signal"] for rule in POLICY]


MessageSignal = Enum("MessageSignal", {s.upper(): s for s in SIGNALS}, type=str)


class MessageCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    signals: list[MessageSignal] = Field(max_length=len(SIGNALS))


class MessageRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError:
                # Framework validation normally includes the rejected input in its response.
                raise HTTPException(422, "Expected a list of documented message indicators") from None

        return handle


def evaluate(check):
    rule = next((rule for rule in POLICY if rule["signal"] in check.signals), POLICY[-1])
    return {"ok": True, "source": "reported_message_indicators",
            "sender_verified": False, **rule}


def register_message_safety(app, authenticate):
    router = APIRouter(route_class=MessageRoute)

    @router.post("/v1/safety/message-check", dependencies=[Depends(authenticate)])
    def check_message(check: MessageCheck):
        return evaluate(check)

    app.include_router(router)


def assess_spoken_message(args):
    try:
        result = evaluate(MessageCheck.model_validate(args))
        # Gemini interprets the description. It cannot verify the message or an account debit.
        scenarios = {
            "loss_reported": "If money has already left your account, seek help immediately.",
            "requests_secret": "If someone is asking for your private login or payment code, that is a strong scam warning.",
            "remote_access": "If they ask for control of your phone or visibility of the screen, that creates a serious risk.",
            "pin_to_receive": "If they ask for a UPI PIN to receive money, that is a strong scam warning.",
            "prize_fee": "If someone demands a payment before releasing a prize, treat the offer as high risk.",
            "threat_and_link": "If they threaten to block a service and supply their own link or callback number, it may be phishing.",
            "urgent_payment": "If they are rushing you to send money, take time to verify the request.",
            "link": "If the message contains a link, its destination and sender still need independent verification.",
            "promotion": "If the message is advertising something you never signed up for, it may be promotional spam.",
            "otp_notice": "If you only received a code, that alone does not establish who sent it or whether fraud is involved.",
        }
        result["reason"] = scenarios.get(result["signal"], result["reason"])
        result["source"] = "interpreted_spoken_description"
        result["instruction"] = "Explain the warning conditionally in the user's language. No sender identity, loss or message content was independently verified. Never repeat private codes."
        return result
    except ValidationError:
        return {"ok": False, "message": "Describe what the sender asked for, leaving out any private details."}


MESSAGE_TOOL = {
    "name": "assess_message",
    "description": (
        "Check a message the user describes. Use only reported warning signs as enum values. "
        "requests_secret means an affirmative request to disclose a password, OTP or payment PIN, "
        "never a notice saying not to share one. pin_to_receive means a UPI PIN is demanded to receive money. "
        "remote_access requires a request to install remote access or share the screen. prize_fee requires a "
        "payment to obtain a prize. threat_and_link requires both threatened service loss and a link/callback. "
        "loss_reported is only for a user explicitly reporting an actual loss, not a claim made by a message. "
        "For an ordinary OTP use otp_notice. Use unclear when unsure. Never request the message verbatim, "
        "codes, account numbers or links. The tool cannot identify the sender or perform actions."
    ),
    "parameters": {"type": "OBJECT", "properties": {"signals": {"type": "ARRAY",
                   "items": {"type": "STRING", "enum": SIGNALS}}}, "required": ["signals"]},
}
