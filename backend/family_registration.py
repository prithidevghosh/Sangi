"""Resolve the sign-in route without starting a phone verification challenge."""
import hashlib

import google.auth
from fastapi import HTTPException
from google.auth.transport.requests import AuthorizedSession
from pydantic import BaseModel, Field


class PhoneNumber(BaseModel):
    phone: str = Field(pattern=r"^\+91[0-9]{10}$")


def phone_directory(project):
    url = f"https://identitytoolkit.googleapis.com/v1/projects/{project}/accounts:lookup"

    def lookup(phone):
        credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        with AuthorizedSession(credentials) as session:
            response = session.post(url, json={"phoneNumber": [phone]}, timeout=8)
            response.raise_for_status()
            return response.json().get("users", [])

    return lookup


def register_signin_route(app, families, lookup):
    @app.post("/v1/family/signin-route")
    def signin_route(body: PhoneNumber):
        try:
            users = lookup(body.phone)
            for user in users:
                if user.get("phoneNumber") == body.phone:
                    family_id = hashlib.sha256(user["localId"].encode()).hexdigest()
                    if families.document(family_id).get().exists:
                        return {"next": "sign-in"}
        except Exception as error:
            raise HTTPException(503, "Registration could not be checked. Please try again.") from error
        return {"next": "sign-up"}
