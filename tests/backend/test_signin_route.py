import unittest
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.family_registration import register_signin_route


class SignInRouteTests(unittest.TestCase):
    def setUp(self):
        self.directory = Mock()
        self.families = Mock()
        self.phone = "+910000000000"
        app = FastAPI()
        register_signin_route(app, self.families, self.directory)
        self.client = TestClient(app)

    def route(self):
        return self.client.post("/v1/family/signin-route", json={"phone": self.phone})

    def test_identity_without_completed_signup_routes_to_signup(self):
        self.directory.return_value = [{"phoneNumber": self.phone, "localId": "unregistered"}]
        self.families.document.return_value.get.return_value.exists = False
        self.assertEqual(self.route().json(), {"next": "sign-up"})

    def test_lookup_failure_does_not_authorize_a_challenge(self):
        self.directory.side_effect = TimeoutError()
        self.assertEqual(self.route().status_code, 503)
        self.families.document.assert_not_called()
