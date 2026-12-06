"""Pair one development phone using Android's Wireless debugging QR, then deploy edits."""

import argparse
import hashlib
import os
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

import qrcode

ROOT = Path(__file__).resolve().parents[1]
APK = ROOT / "app/build/outputs/apk/debug/app-debug.apk"
PAIR_FILE = ROOT / "dist/.paired-device"
DEFAULT_QR = Path.home() / "Downloads/Sangi-Android/Sangi-live.png"
PACKAGE = "in.sanghi.mobile"


def adb(*args, data=None, timeout=20):
    result = subprocess.run(
        ["adb", *args],
        check=False,
        input=data,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip())
    return result.stdout.strip()


def services(service_type):
    found = {}
    for line in adb("mdns", "services").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1].rstrip(".") == service_type:
            found[parts[0]] = parts[2]
    return found


def pair(qr_path):
    name = "studio-" + secrets.token_hex(6)
    password = secrets.token_hex(8)
    qr_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=qr_path.parent, delete=False) as f:
        qrcode.make(f"WIFI:T:ADB;S:{name};P:{password};;").save(f, format="PNG")
    os.replace(f.name, qr_path)
    print(f"Waiting for the Wireless debugging scanner: {qr_path}", flush=True)
    try:
        for _ in range(1800):
            endpoint = services("_adb-tls-pairing._tcp").get(name)
            if endpoint:
                response = adb("pair", endpoint, data=password + "\n")
                match = re.search(r"\[guid=([\w.-]+)\]", response)
                if not match:
                    raise RuntimeError(
                        "Pairing did not return a device identity. Generate a new QR."
                    )
                return match[1]
            time.sleep(1)
        raise RuntimeError("Pairing expired. Run the tool again for a fresh QR.")
    finally:
        qr_path.unlink(missing_ok=True)


def paired_transport(guid):
    # Wi-Fi ports change after reconnect. Resolve only the device that answered this pairing QR.
    for line in adb("devices").splitlines()[1:]:
        parts = line.split()
        if (
            len(parts) >= 2
            and parts[1] == "device"
            and parts[0].rstrip(".") == guid + "._adb-tls-connect._tcp"
        ):
            return parts[0]
    endpoint = services("_adb-tls-connect._tcp").get(guid)
    if endpoint:
        adb("connect", endpoint)
        if adb("-s", endpoint, "shell", "getprop", "persist.adb.wifi.guid") == guid:
            return endpoint
    return None


def fingerprint():
    files = [
        p
        for name in ("app/src/main", "app/src/debug", "app/libs")
        for p in (ROOT / name).rglob("*")
    ]
    files += list((ROOT / "gradle").rglob("*"))
    files += [
        ROOT / path
        for path in (
            "app/build.gradle",
            "build.gradle",
            "gradle.properties",
            "settings.gradle",
            "gradlew",
        )
    ]
    digest = hashlib.sha256()
    for path in sorted(files):
        if path.is_file():
            digest.update(str(path.relative_to(ROOT)).encode() + b"\0")
            digest.update(path.read_bytes())
    return digest.digest()


def watch(resolve):
    installed = failed_build = None
    waiting = False
    env = os.environ.copy()
    studio_jdk = "/Applications/Android Studio.app/Contents/jbr/Contents/Home"
    if not env.get("JAVA_HOME") and Path(studio_jdk).is_dir():
        env["JAVA_HOME"] = studio_jdk
    while True:
        try:
            serial = resolve()
            if not serial or adb("-s", serial, "get-state") != "device":
                if not waiting:
                    print("Waiting for the paired phone on Wi-Fi.", flush=True)
                waiting = True
                time.sleep(2)
                continue
            if waiting:
                print("Phone reconnected.", flush=True)
            waiting = False
            stamp = fingerprint()
            if stamp != installed and stamp != failed_build:
                time.sleep(0.6)
                if stamp != fingerprint():
                    continue
                if subprocess.run(
                    ["./gradlew", ":app:assembleDebug", "--console=plain"],
                    check=False,
                    cwd=ROOT,
                    env=env,
                ).returncode:
                    failed_build = stamp
                    print(
                        "Build failed. Keeping the installed version until the next edit.",
                        flush=True,
                    )
                    continue
                if stamp != fingerprint():
                    continue
                adb("-s", serial, "install", "-r", str(APK), timeout=120)
                launch = adb(
                    "-s", serial, "shell", "am", "start", "-W", "-n", PACKAGE + "/in.sanghi.ride.Home"
                )
                if "Status: ok" not in launch:
                    raise RuntimeError("Android did not confirm the launch: " + launch)
                installed, failed_build = stamp, None
                print("Sangi updated and launched. Watching for edits.", flush=True)
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            print(f"Device unavailable or deployment failed: {error}", flush=True)
            time.sleep(4)
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--new-pair", action="store_true", help="Choose another phone using a fresh QR."
    )
    parser.add_argument("--qr", type=Path, default=DEFAULT_QR)
    args = parser.parse_args()
    adb("start-server")
    if args.new_pair or not PAIR_FILE.exists():
        guid = pair(args.qr)
        PAIR_FILE.parent.mkdir(parents=True, exist_ok=True)
        PAIR_FILE.write_text(guid)
    else:
        guid = PAIR_FILE.read_text().strip()
    watch(lambda: paired_transport(guid))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
