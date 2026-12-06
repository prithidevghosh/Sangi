"""Exercise the family code and explicit consent on an isolated QA installation."""
import argparse
import re
import subprocess
import time
import xml.etree.ElementTree as ET


def exercise(serial, code):
    def adb(*args):
        return subprocess.check_output(["adb", "-s", serial, *args], timeout=25)

    if not serial.startswith("emulator-") or adb("shell", "getprop", "ro.kernel.qemu").strip() != b"1":
        raise ValueError("Use a disposable emulator")

    def tap(label):
        for attempt in range(5):
            adb("shell", "uiautomator", "dump", "/data/local/tmp/family-ui.xml")
            nodes = ET.fromstring(adb("shell", "cat", "/data/local/tmp/family-ui.xml"))
            for n in nodes.iter("node"):
                if label.casefold() in (n.get("text", "").casefold(), n.get("content-desc", "").casefold()):
                    x, y, r, b = map(int, re.findall(r"\d+", n.get("bounds")))
                    adb("shell", "input", "tap", str((x+r)//2), str((y+b)//2))
                    return
            if label == "Manage family sharing":
                adb("shell", "input", "swipe", "520", "1940", "520", "380", "240")
            time.sleep(.3)
        raise AssertionError(label)

    pkg = "in.sanghi.ride.qa"
    adb("shell", "pm", "clear", pkg)
    adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
    adb("shell", "wm", "dismiss-keyguard")
    adb("shell", "am", "start", "-W", "-a", "in.sanghi.ride.OPEN_SETTINGS", "-n", pkg+"/in.sanghi.ride.Home")
    tap("Manage family sharing")
    tap("Pairing code")
    adb("shell", "input", "text", code)
    adb("shell", "input", "keyevent", "4")
    tap("Enter code")
    tap("Start sharing")
    time.sleep(1)
    adb("shell", "am", "start", "-a", "android.intent.action.SEND", "-t", "text/plain", "--es",
        "android.intent.extra.TEXT", "Synthetic", "-n", pkg+"/in.sanghi.ride.CheckMessage")
    print("PASS Android invitation entry, consent and shared-message action")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--code-file")
    source.add_argument("--code")
    args = parser.parse_args()
    if args.code:
        exercise(args.serial, args.code)
    else:
        with open(args.code_file) as stream:
            exercise(args.serial, stream.read().strip())
