import json
import unittest
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.message_safety import MESSAGE_TOOL, POLICY, SIGNALS, assess_spoken_message, register_message_safety


class MessageSafetyTest(unittest.TestCase):
    def test_reported_requests_have_different_levels_and_no_sender_authentication(self):
        for signal, level in [
            ("requests_secret", "high_risk"), ("remote_access", "high_risk"), ("pin_to_receive", "high_risk"),
            ("prize_fee", "high_risk"), ("threat_and_link", "high_risk"), ("urgent_payment", "caution"),
            ("link", "caution"), ("promotion", "possible_promotion"), ("otp_notice", "inconclusive"),
            ("unclear", "inconclusive"), ("too_long", "inconclusive"), ("loss_reported", "urgent_help"),
        ]:
            with self.subTest(signal=signal):
                result = assess_spoken_message({"signals": [signal]})
                self.assertEqual(result["level"], level)
                self.assertFalse(result["sender_verified"])
                self.assertTrue(result["reason"] and result["next"])

    def test_code_notice_and_a_later_request_dont_cancel_each_other_out(self):
        result = assess_spoken_message({"signals": ["otp_notice", "promotion", "requests_secret"]})
        self.assertEqual(result["signal"], "requests_secret")
        result = assess_spoken_message({"signals": ["link", "requests_secret", "loss_reported"]})
        self.assertEqual(result["level"], "urgent_help")
        self.assertIn("1930", result["next"])
        self.assertEqual(assess_spoken_message({"signals": []})["level"], "inconclusive")

    def test_inferred_speech_is_conditional_even_for_reported_loss(self):
        for signal in ("loss_reported", "requests_secret", "otp_notice", "promotion"):
            result = assess_spoken_message({"signals": [signal]})
            self.assertEqual(result["source"], "interpreted_spoken_description")
            self.assertTrue(result["reason"].startswith("If "))
            self.assertNotIn("You reported", result["reason"])

    def test_raw_values_do_not_enter_tool_response(self):
        for data in [{"signals": ["123456"]}, {"signals": [], "message": "123456"}, {"otp": "123456"},
                     {"signals": "123456"}]:
            result = assess_spoken_message(data)
            self.assertFalse(result["ok"])
            self.assertNotIn("123456", json.dumps(result))

    def test_android_asset_and_model_schema_follow_the_same_decisions(self):
        root = Path(__file__).resolve().parents[2]
        self.assertEqual(json.loads((root / "app/src/main/assets/message_policy.json").read_text()), POLICY)
        schema = MESSAGE_TOOL["parameters"]["properties"]["signals"]["items"]
        self.assertEqual(schema["enum"], SIGNALS)
        self.assertEqual(len(SIGNALS), len(set(SIGNALS)))

    def test_endpoint_authenticates_and_forbids_unrecognized_input(self):
        def auth():
            raise HTTPException(status_code=401)
        app = FastAPI()
        register_message_safety(app, auth)
        client = TestClient(app)
        path = "/v1/safety/message-check"
        self.assertEqual(client.post(path, json={"signals": ["link"]}).status_code, 401)
        app.dependency_overrides[auth] = lambda: "test-device"
        self.assertEqual(client.post(path, json={"signals": ["requests_secret"]}).json()["level"], "high_risk")
        for payload in ({"signals": [], "body": "secret-value"}, {"signals": ["secret-value"]}):
            invalid = client.post(path, json=payload)
            self.assertEqual(invalid.status_code, 422)
            self.assertNotIn("secret-value", invalid.text)
        self.assertIn("requestBody", app.openapi()["paths"][path]["post"])
        self.assertEqual(app.openapi()["components"]["schemas"]["MessageSignal"]["enum"], SIGNALS)
