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
    def pixels():
        raw = adb("exec-out", "screencap")
        width, height, fmt = struct.unpack_from("<III", raw)
        header = len(raw) - width * height * 4
        assert fmt in (1, 2) and header in (12, 16), (fmt, header)

        def pixel(x, y):
            pos = header + (width * y + x) * 4
            return tuple(raw[pos:pos+3])
        return width, pixel

    def middle(node):
        _, top, _, bottom = bounds(node)
        return (bottom + top) // 2

    width, pixel = pixels()
    assert pixel(width // 25, middle(texts["Sangi"])) == (253, 226, 194)
    assert pixel(width // 25, middle(texts["Talk to Sangi"])) == (255, 249, 239)
    left, top, right, bottom = bounds(texts["Settings"])
    adb("shell", "input", "tap", str((left + right)//2), str((top + bottom)//2))
    time.sleep(.35)
    settings = nodes()
    assert any(n.get("content-desc") == "Back to Sangi" for n in settings)
    assert any(n.get("text") == "Uber and YouTube" for n in settings)
    assert any(n.get("content-desc") == "Manage app access in Android" for n in settings)
    adb("shell", "input", "keyevent", "KEYCODE_BACK")
    assert any(n.get("text") == "Talk to Sangi" for n in nodes())
    # Follow first-run navigation. An unillustrated system form used to appear here.
    adb("shell", "pm", "clear", pkg)
    adb("shell", "am", "start", "-W", "-n", pkg + "/in.sanghi.ride.Home")
    join = next(n for n in nodes() if n.get("text") == "Join a family" and n.get("clickable") == "true")
    left, top, right, bottom = bounds(join)
    adb("shell", "input", "tap", str((left + right)//2), str((top + bottom)//2))
    family = {n.get("text"): n for n in nodes()}
    for label in ("Sangi", "Join a family", "Scan QR code", "Enter code"):
        assert label in family, (label, family.keys())
    width, pixel = pixels()
    title_y = middle(family["Join a family"])
    assert pixel(width // 25, title_y) == (253, 226, 194)
    assert pixel(width // 25, middle(family["Scan QR code"])) == (255, 249, 239)
    # The family print beside the title must contain illustration detail.
    print_colors = {pixel(x, title_y) for x in range(width * 68 // 100, width * 90 // 100, 3)}
    assert len(print_colors) > 12, "Family album illustration is missing"
    print("PASS native home, Settings, family artwork, paper surfaces and invite actions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    exercise(parser.parse_args().serial)
