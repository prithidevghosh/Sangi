"""Bind only to emulator loopback forwarding. The upstream is a protocol fixture."""

from datetime import datetime, timezone
import hashlib
import sys
from unittest.mock import patch
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.api import create_app

async def inspect_fixture_audio(model, token, transcript, pcm, facts, *, client=None):
    # This local protocol peer produces silence and a fixed marker in place of speech.
    return (transcript == "fixture question" and pcm == bytes(1920),
            facts["dialogue_step"] if facts["dialogue_step"] in {"review", "final_pickup"} else "none")


FIXTURE_CHANNEL = "UC" + "a" * 22


async def fixture_channel_id(source, client):
    if source not in ("@FixtureChannel", FIXTURE_CHANNEL):
        raise ValueError("Unknown fixture channel")
    return FIXTURE_CHANNEL


async def fixture_uploads(channel, client):
    if channel != FIXTURE_CHANNEL:
        raise ValueError("Unknown fixture channel")
    return "Fixture channel", [(datetime.now(timezone.utc), "dQw4w9WgXcQ", "Taught channel – second performance")]


if __name__ == "__main__":
    app = create_app(
        devices={hashlib.sha256(b"fixture-only").hexdigest(): "emulator"},
        model="projects/fixture/locations/us-central1/publishers/google/models/gemini-3.8-live",
        access_token=lambda: "simulation",
        db=sys.argv[1],
        upstream="ws://127.0.0.1:8786/test",
    )
    with (patch("backend.voice.inspect_speech", inspect_fixture_audio),
          patch("backend.youtube_routines.channel_id", fixture_channel_id),
          patch("backend.youtube_routines.uploads", fixture_uploads)):
        uvicorn.run(app, host="127.0.0.1", port=8790, access_log=False, log_level="warning")
