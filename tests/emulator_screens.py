"""Check the native launch screen and full-page Settings on a disposable emulator."""
import argparse
import re
import subprocess
import xml.etree.ElementTree as ET


def check(serial):
    def shell(*args):
        return subprocess.check_output(["adb", "-s", serial, "shell", *args], text=True, timeout=20)

    if not serial.startswith("emulator-") or shell("getprop", "ro.kernel.qemu").strip() != "1":
        raise ValueError("Use a disposable emulator")
    package = "in.sanghi.ride.qa"

    def screen():
        shell("uiautomator", "dump", "/data/local/tmp/sangi-screens.xml")
        return list(ET.fromstring(shell("cat", "/data/local/tmp/sangi-screens.xml")).iter("node"))

    def bounds(nodes, label):
        node = next(n for n in nodes if label in (n.get("text"), n.get("content-desc")))
        return tuple(map(int, re.findall(r"\d+", node.get("bounds"))))

    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    shell("am", "force-stop", package)
    shell("am", "start", "-W", "-n", package + "/in.sanghi.ride.Home")
    home = screen()
    title = bounds(home, "Sangi")
    settings = bounds(home, "Settings")
    talk = bounds(home, "Talk to Sangi")
    bounds(home, "Tap the mic and speak in your language.")
    assert title[0] < settings[0] and settings[3] < talk[1]
    shell("input", "tap", str((settings[0] + settings[2]) // 2), str((settings[1] + settings[3]) // 2))
    page = screen()
    assert bounds(page, "Back to Sangi")[1] < bounds(page, "Settings")[1] < bounds(page, "Ride assistance")[1]
    assert bounds(page, "Ride assistance")[1] < bounds(page, "Voice")[1]
    top = bounds(page, "Settings")
    x = str((top[0] + top[2]) // 2)
    display = re.findall(r"(\d+)x(\d+)", shell("wm", "size"))
    _, height = map(int, display[-1])
    for _ in range(2):
        shell("input", "swipe", x, str(height * 4 // 5), x, str(height // 4), "400")
    page = screen()
    bounds(page, "Call protection settings")
    bounds(page, "Pickup location")
    shell("input", "keyevent", "KEYCODE_BACK")
    bounds(screen(), "Talk to Sangi")
    print("PASS native home, Settings, system controls and Back")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    check(parser.parse_args().serial)
