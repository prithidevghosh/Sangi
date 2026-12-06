import unittest
from fastapi import HTTPException
from pydantic import ValidationError
from backend.family import account_id, Invite, Activity, Member


class FamilyAccessTests(unittest.TestCase):
    def setUp(self):
        self.claims = {"iss": "https://securetoken.google.com/test", "sub": "one",
                       "phone_number": "+911234567890", "firebase": {"sign_in_provider": "phone"}}

    def test_phone_verified_owner_is_scoped_to_account(self):
        first = account_id(self.claims, "test")
        self.assertNotEqual(first, account_id(dict(self.claims, sub="two"), "test"))
        for changes in ({"iss": "other"}, {"phone_number": ""}, {"firebase": {"sign_in_provider": "anonymous"}}):
            with self.assertRaises(HTTPException):
                account_id(dict(self.claims, **changes), "test")

    def test_bad_codes_blank_names_and_unrecognized_activity_are_rejected(self):
        for model, data in [(Invite, {"code": "123"}), (Member, {"name": " ", "relationship": "Dad"}),
                            (Activity, {"kind": "raw_transcript", "at": 1, "member": "a"*20,
                                        "id": "9ad4b449-8c59-43d5-b80e-23c7b37e4941"})]:
            with self.assertRaises(ValidationError):
                model(**data)
