"""Write the Expo dev-client QR and provision a single development phone once."""

import argparse
import json
import os
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import ProxyHandler, Request, build_opener

import qrcode
from live_phone import PAIR_FILE, ROOT, adb, pair, paired_transport

PACKAGE = "in.sanghi.mobile"
DEFAULT_APK = ROOT / "mobile/android/app/build/outputs/apk/debug/app-debug.apk"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--server",
        required=True,
        help="LAN URL printed by Expo, e.g. http://192.168.1.2:8081",
    )
    parser.add_argument(
        "--device", help="ADB serial of an already authorised test phone"
    )
    parser.add_argument(
        "--qr-only", action="store_true", help="Only refresh the Expo project QR"
    )
    parser.add_argument(
        "--new-pair", action="store_true", help="Pair a different phone."
    )
    parser.add_argument("--apk", type=Path, default=DEFAULT_APK)
    parser.add_argument(
        "--out", type=Path, default=Path.home() / "Downloads/Sanghi-Android"
    )
    args = parser.parse_args()
    server = args.server.rstrip("/")
    opener = build_opener(ProxyHandler({}))
    with opener.open(server + "/status", timeout=5) as response:
        if response.read() != b"packager-status:running":
            parser.error("Start the Sanghi Expo development server first.")
    manifest_request = Request(
        server, headers={"expo-platform": "android", "Accept": "application/expo+json"}
    )
    with opener.open(manifest_request, timeout=8) as response:
        manifest = json.load(response)
    if (
        manifest.get("extra", {})
        .get("expoClient", {})
        .get("android", {})
        .get("package")
        != PACKAGE
    ):
        parser.error("This Metro server is running a different project.")
    url = "exp+sanghi://expo-development-client/?url=" + quote(server, safe="")
    args.out.mkdir(parents=True, exist_ok=True)
    qr = args.out / "Sanghi-Expo.png"
    qrcode.make(url, box_size=12, border=5).save(qr)
    print(f"Expo project QR: {qr}", flush=True)
    if args.qr_only:
        return
    if not args.apk.is_file():
        parser.error("Build the Sanghi Expo development APK first.")
    serial = args.device
    if not serial:
        guid = (
            PAIR_FILE.read_text().strip()
            if PAIR_FILE.is_file() and not args.new_pair
            else None
        )
        if not guid:
            guid = pair(args.out / "Sanghi-Expo-setup.png")
            PAIR_FILE.parent.mkdir(parents=True, exist_ok=True)
            PAIR_FILE.write_text(guid)
        print("Waiting for the paired Android device.", flush=True)
        while not serial:
            serial = paired_transport(guid)
            if not serial:
                time.sleep(1)
    if adb("-s", serial, "get-state") != "device":
        parser.error("The selected phone has to authorise this Mac.")
    print(
        adb("-s", serial, "install", "-r", os.fspath(args.apk), timeout=180), flush=True
    )
    result = adb(
        "-s",
        serial,
        "shell",
        "am",
        "start",
        "-W",
        "-a",
        "android.intent.action.VIEW",
        "-d",
        url,
        "-p",
        PACKAGE,
    )
    if "Status: ok" not in result:
        raise RuntimeError(result)
    print("Opened Sanghi in the Expo development client.", flush=True)


if __name__ == "__main__":
    main()
