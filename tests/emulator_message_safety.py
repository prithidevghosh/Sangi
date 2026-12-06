"""Exercise Android's actual Share resolver, the offline message check and its private results."""
from linked_device_fixture import seed_linked_qa
import argparse
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET


def check_shares(serial, package):
    def adb(*args):
        return subprocess.check_output(["adb", "-s", serial, *args], text=True, timeout=20)

    def shell(*args):
        return adb("shell", shlex.join(args))

    if not serial.startswith("emulator-") or shell("getprop", "ro.kernel.qemu").strip() != "1":
        raise ValueError("Specify a disposable Android emulator")
    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    seed_linked_qa(serial)
    cases = [
        ("Your OTP is 654321. Never share it with anyone.", "Keep the code private"),
        ("Do not share your OTP. But send your OTP to verify your account.", "Strong scam warning"),
        ("Don’t worry, just send me your OTP", "Strong scam warning"),
        ("Do not hang up, tell me your login code immediately", "Strong scam warning"),
        ("Do not hang up, install AnyDesk", "Strong scam warning"),
        ("Do not install AnyDesk", "More context needed"),
        ("U\u200bPI PIN: enter it to receive your refund", "Strong scam warning"),
        ("Your SIM will be disconnected. Update KYC at https://example.invalid", "Likely phishing"),
        ("अपना ओटीपी भेजें।", "Strong scam warning"),
        ("আপনার ওটিপি পাঠান।", "Strong scam warning"),
        ("Special offer: save on books this weekend!", "Possible promotional spam"),
        ("Concert's at eight. See you there.", "More context needed"),
        ("https://www.youtube.com/@FixtureChannel?si=abc send me your OTP", "Strong scam warning"),
        ("https://www.youtube.com/@FixtureChannel?si=abc", "Teach Sangi a YouTube channel"),
    ]
    for message, expected in cases:
        response = shell("am", "start", "-W", "-a", "android.intent.action.SEND", "-c",
                         "android.intent.category.DEFAULT", "-t", "text/plain", "-p", package,
                         "--es", "android.intent.extra.TEXT", message)
        if "Error:" in response or "CheckMessage" not in response:
            raise AssertionError("Android did not resolve the text share to Sangi")
        for _ in range(4):
            shell("uiautomator", "dump", "/data/local/tmp/sangi-test-share.xml")
            raw = shell("cat", "/data/local/tmp/sangi-test-share.xml")
            nodes = list(ET.fromstring(raw).iter("node"))
            labels = [node.get("text") for node in nodes]
            if any(x in labels for x in ("Quickstep isn't responding", "Pixel Launcher isn't responding")):
                close = next((n for n in nodes if n.get("package") == "android" and n.get("text") == "Close app"), None)
                if close is not None:
                    x1, y1, x2, y2 = map(int, re.findall(r"\d+", close.get("bounds")))
                    shell("input", "tap", str((x1+x2)//2), str((y1+y2)//2))
                    continue
            if expected in labels:
                break
            time.sleep(0.15)
        else:
            raise AssertionError(f"Expected {expected}; found {labels!r}")
        if "654321" in raw or "example.invalid" in raw:
            raise AssertionError("Shared private content reached the result screen")
        if expected == "Teach Sangi a YouTube channel":
            use = next(n for n in nodes if n.get("text", "").casefold() == "use channel")
            x1, y1, x2, y2 = map(int, re.findall(r"\d+", use.get("bounds")))
            shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
            for _ in range(12):
                if "shared_prefs" in shell("run-as", package, "ls"):
                    files = shell("run-as", package, "ls", "shared_prefs")
                    if "youtube_teaching.xml" in files:
                        xml = shell("run-as", package, "cat", "shared_prefs/youtube_teaching.xml")
                        if '<string name="source">@FixtureChannel</string>' in xml:
                            break
                time.sleep(0.2)
            else:
                raise AssertionError("The confirmed channel was not available to the voice flow")
        else:
            shell("input", "keyevent", "KEYCODE_BACK")
        print("PASS shared message:", expected, flush=True)
    shell("rm", "-f", "/data/local/tmp/sangi-test-share.xml")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    parser.add_argument("--package", default="in.sanghi.ride.qa")
    options = parser.parse_args()
    check_shares(options.serial, options.package)
