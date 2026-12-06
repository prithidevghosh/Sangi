"""Standalone family website using the same database as the Android pilot."""
import hashlib
import os

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from google.cloud import firestore

from . import family

project = os.environ["GOOGLE_CLOUD_PROJECT"]
db = firestore.Client(project=project)
app = FastAPI(title="Sangi family journal")


def installation(credentials=Depends(family.bearer)):
    if credentials:
        device = hashlib.sha256(credentials.credentials.encode()).hexdigest()
        if db.collection("sangi_testers").document(device).get().exists:
            return device
    raise HTTPException(401, "An activated Sangi installation is required.")


@app.get("/")
def home():
    return RedirectResponse("/family/")


family.install(app, db, installation, project)
