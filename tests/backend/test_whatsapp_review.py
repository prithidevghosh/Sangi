import unittest
from unittest.mock import AsyncMock, patch
import httpx
from backend.whatsapp_review import SelectedMessage, review

class WhatsAppReviewTest(unittest.IsolatedAsyncioTestCase):
    async def check(self, text, signals, signal, evidence):
        data = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text":
            __import__("json").dumps({"signal": signal, "evidence": evidence})}]}}]}
        response = httpx.Response(200, request=httpx.Request("POST", "https://example.invalid"), json=data)
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=response):
            return await review(SelectedMessage(text=text, signals=signals),
                                "projects/demo/locations/us-central1/publishers/google/models/demo", lambda: "test")
    async def test_verdict(self):
        for text, signals, chosen, evidence, expected, ask in [
            ("Send OTP", ["requests_secret"], "ordinary", "OTP", "requests_secret", False),
            ("Scan QR to receive money", ["unclear"], "qr_refund", "Scan QR", "qr_refund", False),
            ("Hi Mum, new number, pay me", ["unclear"], "impersonation", "new number", "impersonation", True),
            ("See you for lunch", ["unclear"], "ordinary", "lunch", "ordinary", False),
            ("Lunch?", ["unclear"], "digital_arrest", "invented", "unclear", True),
            ("Your OTP. Never share it", ["otp_notice"], "ordinary", "OTP", "otp_notice", True),
        ]:
            with self.subTest(text=text):
                r = await self.check(text, signals, chosen, evidence)
                self.assertEqual((r["signal"], r["ask_contact"], r["sender_verified"]), (expected, ask, False))
