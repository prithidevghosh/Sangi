"""Loopback-only QA server backed by Firebase Auth and Firestore emulators."""
import os

import httpx
from fastapi import Depends, FastAPI, HTTPException
from google.cloud import firestore
from backend import family

PROJECT = "demo-sangi"
os.environ["FIRESTORE_EMULATOR_HOST"] = "127.0.0.1:18089"
app = FastAPI()


@app.get("/v1/family/config")
def local_config():
    return {"projectId": PROJECT, "authDomain": "localhost", "apiKey": "emulator-only", "localEmulator": True}


def verified(token, _request, audience):
    response = httpx.post(
        "http://127.0.0.1:19199/identitytoolkit.googleapis.com/v1/accounts:lookup?key=emulator-only",
        json={"idToken": token}, timeout=5)
    if response.status_code != 200:
        raise ValueError("Invalid emulator account")
    user = response.json()["users"][0]
    return {"sub": user["localId"], "phone_number": user.get("phoneNumber"),
            "iss": f"https://securetoken.google.com/{audience}", "firebase": {"sign_in_provider": "phone"}}


def fixture_phone(credentials=Depends(family.bearer)):
    if not credentials or credentials.credentials != "fixture-only":
        raise HTTPException(401)
    return os.getenv("SANGI_TEST_PHONE", "emulator-phone")


def lookup_phone(phone):
    response = httpx.post(
        f"http://127.0.0.1:19199/identitytoolkit.googleapis.com/v1/projects/{PROJECT}/accounts:lookup",
        headers={"Authorization": "Bearer owner"}, json={"phoneNumber": [phone]}, timeout=5)
    response.raise_for_status()
    return response.json().get("users", [])


family.install(app, firestore.Client(project=PROJECT), fixture_phone, PROJECT, verify=verified, lookup_phone=lookup_phone)
