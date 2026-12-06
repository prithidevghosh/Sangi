"""Check the installed native home and Settings screens on a disposable emulator."""
from linked_device_fixture import seed_linked_qa
import argparse
import re
import struct
import subprocess
import time
import xml.etree.ElementTree as ET


def exercise(serial):
    pkg = "in.sanghi.ride.qa"

    def adb(*args):
        return subprocess.check_output(["adb", "-s", serial, *args], timeout=20)

    if not serial.startswith("emulator-") or adb("shell", "getprop", "ro.kernel.qemu").strip() != b"1":
        raise ValueError("Use a disposable emulator")

    def nodes():
        adb("shell", "uiautomator", "dump", "/data/local/tmp/sangi-home.xml")
        return list(ET.fromstring(adb("shell", "cat", "/data/local/tmp/sangi-home.xml")).iter("node"))

    def bounds(node):
        return tuple(map(int, re.findall(r"\d+", node.get("bounds"))))

    adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
    adb("shell", "wm", "dismiss-keyguard")
    seed_linked_qa(serial)
    adb("shell", "am", "start", "-W", "-n", pkg + "/in.sanghi.ride.Home")
    current = nodes()
    texts = {n.get("text"): n for n in current}
    for item in ("Sangi", "Settings", "Talk to Sangi", "Check this call"):
        assert item in texts, (item, texts.keys())
    assert texts["Talk to Sangi"].get("clickable") == "true"
    # Sample the outside margin beside the title and the centre of the cream
    # voice panel's left margin. This also catches the legacy flat layout.
    raw = adb("exec-out", "screencap")
    width, height, fmt = struct.unpack_from("<III", raw)
    assert fmt in (1, 2), fmt
    header = len(raw) - width * height * 4
    assert header in (12, 16), header

    def margin(label):
        _, top, _, bottom = bounds(texts[label])
        pos = header + (width * ((bottom + top) // 2) + width // 25) * 4
        return tuple(raw[pos:pos+3])

    assert margin("Sangi") == (253, 226, 194), margin("Sangi")
    assert margin("Talk to Sangi") == (255, 249, 239), margin("Talk to Sangi")
    left, top, right, bottom = bounds(texts["Settings"])
    adb("shell", "input", "tap", str((left + right)//2), str((top + bottom)//2))
    time.sleep(.35)
    settings = nodes()
    assert any(n.get("content-desc") == "Back to Sangi" for n in settings)
    assert any(n.get("text") == "Uber and YouTube" for n in settings)
    assert any(n.get("content-desc") == "Manage app access in Android" for n in settings)
    adb("shell", "input", "keyevent", "KEYCODE_BACK")
    assert any(n.get("text") == "Talk to Sangi" for n in nodes())
    print("PASS native companion home colors, voice action, styled Settings and back navigation.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    exercise(parser.parse_args().serial)
