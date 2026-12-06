from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import sqlite3
import tempfile
import unittest

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from backend.store import BookingStore
from backend.trusted_check import digest, register_trusted_check


class TrustedCheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = BookingStore(folder.name + "/checks.sqlite3")
        app = FastAPI()

        def owner(authorization: str = Header(default="")):
            if authorization not in ("Bearer phone", "Bearer other"):
                raise HTTPException(401)
            return authorization

        register_trusted_check(app, owner, self.store)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.auth = {"authorization": "Bearer phone"}

    def test_public_page_preview_cannot_answer_and_owner_sees_only_recorded_reply(self):
        self.assertEqual(self.client.post("/v1/trusted-checks", json={"topic":"money"}).status_code, 401)
        check = self.client.post("/v1/trusted-checks", headers=self.auth, json={"topic":"money"}).json()
        path, token = check["link_path"].split("#")
        status_path = "/v1/trusted-checks/" + check["id"]
        self.assertEqual(self.client.get(status_path, headers={"authorization":"Bearer other"}).status_code,404)
        self.assertEqual(self.client.get(path).status_code,200)
        self.assertEqual(self.client.get("/trusted-check.js").status_code,200)
        self.assertIn("send money", self.client.post("/public/trusted-check/open",json={"token":token}).json()["question"])
        self.assertEqual(self.client.get(status_path,headers=self.auth).json()["state"],"waiting")
        result = self.client.post("/public/trusted-check/answer", json={"token":token,"answer":"no"})
        self.assertEqual(result.json(), {"received": True})
        self.assertEqual(self.client.get(status_path,headers=self.auth).json()["state"],"no")
        self.assertEqual(self.client.post("/public/trusted-check/answer",json={"token":token,"answer":"yes"}).status_code,410)
        self.assertEqual(self.client.post("/public/trusted-check/open",json={"token":token}).status_code,410)
        with sqlite3.connect(self.store.path) as db:
            self.assertEqual(db.execute("SELECT token_hash FROM trusted_checks").fetchone(),(digest(token),))

    def test_expiry_invalid_inputs_and_simultaneous_answers(self):
        now = datetime.now(timezone.utc)
        token = "x" * 43
        self.store.create_check("1" * 32, "Bearer phone", digest(token), "message", now-timedelta(seconds=1))
        self.assertEqual(self.client.get("/v1/trusted-checks/"+ "1"*32,headers=self.auth).json()["state"],"expired")
        self.assertFalse(self.store.answer_check(digest(token),"yes",now))
        self.assertEqual(self.client.post("/v1/trusted-checks",headers=self.auth,json={"topic":"arbitrary text"}).status_code,422)
        check = self.client.post("/v1/trusted-checks",headers=self.auth,json={"topic":"message"}).json()
        hashed = digest(check["link_path"].split("#")[1])
        with ThreadPoolExecutor(max_workers=2) as pool:
            answers = list(pool.map(lambda a: self.store.answer_check(hashed,a,now), ["no","yes"]))
        self.assertEqual(sum(answers), 1)
