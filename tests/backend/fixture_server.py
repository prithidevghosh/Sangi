"""Bind only to emulator loopback forwarding. The upstream is a protocol fixture."""

import hashlib
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.api import create_app

if __name__ == "__main__":
    app = create_app(
        devices={hashlib.sha256(b"fixture-only").hexdigest(): "emulator"},
        model="projects/fixture/locations/us-central1/publishers/google/models/gemini-live-2.5-flash-native-audio",
        access_token=lambda: "simulation",
        db=sys.argv[1],
        upstream="ws://127.0.0.1:8786/test",
    )
    uvicorn.run(app, host="127.0.0.1", port=8790, access_log=False, log_level="warning")
