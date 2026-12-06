"""Run locally with python -m backend.main. One worker owns session leases."""

import hashlib
import os
from pathlib import Path
import uvicorn
from dotenv import load_dotenv
from .vertex import VertexLive
from .api import create_app

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".sangi-local"


def main():
    credential = (LOCAL / "device-token").read_text().strip()
    if not credential:
        raise SystemExit("Run tools/configure_backend.py first")
    load_dotenv(ROOT / ".env")
    vertex = VertexLive(
        os.getenv("GOOGLE_CLOUD_PROJECT", "").strip(),
        os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
    )
    app = create_app(
        devices={hashlib.sha256(credential.encode()).hexdigest(): "development-phone"},
        access_token=vertex.access_token,
        upstream=vertex.endpoint,
        model=vertex.model,
        db=LOCAL / "bookings.sqlite3",
    )
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8791,
        ssl_certfile=str(LOCAL / "cert.pem"),
        ssl_keyfile=str(LOCAL / "key.pem"),
        ws_max_size=262144,
        access_log=False,
    )


if __name__ == "__main__":
    main()
