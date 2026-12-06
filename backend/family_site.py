"""Standalone family website using the same database as the Android pilot."""
import os

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from google.cloud import firestore

from . import family

project = os.environ["GOOGLE_CLOUD_PROJECT"]
db = firestore.Client(project=project)
app = FastAPI(title="Sangi family journal")


@app.get("/")
def home():
    return RedirectResponse("/family/")


family.install(app, db, family.installation_id, project)
