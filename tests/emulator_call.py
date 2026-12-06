"""Exercise Android Telecom and call-safety UI on a disposable emulator with the QA package."""
from linked_device_fixture import seed_linked_qa
import argparse
import re
import subprocess
import time
import xml.etree.ElementTree as ET


def run(serial):
    def adb(*args, check=True):
        return subprocess.run(["adb", "-s", serial, *args], text=True, capture_output=True, check=check).stdout.strip()

    def shell(*args, **kwargs):
        return adb("shell", *args, **kwargs)

    if not serial.startswith("emulator-") or shell("getprop", "ro.kernel.qemu") != "1":
        raise ValueError("Call fixtures require a disposable emulator")
    pkg = "in.sanghi.ride.qa"
    role = "android.app.role.CALL_SCREENING"
    fake = "5550109"

    def until(read, message, seconds=16):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = read()
            if value:
                return value
            time.sleep(.25)
        raise AssertionError(message)

    def tap(label):
        def button():
            shell("uiautomator", "dump", "/sdcard/sangi-call-test.xml", check=False)
            xml = shell("cat", "/sdcard/sangi-call-test.xml", check=False)
            try:
                nodes = ET.fromstring(xml).iter("node")
                return next((n.get("bounds") for n in nodes if n.get("text") == label), None)
            except ET.ParseError:
                return None
        bounds = list(map(int, re.findall(r"\d+", until(button, f"Missing UI control {label}"))))
        shell("input", "tap", str((bounds[0]+bounds[2])//2), str((bounds[1]+bounds[3])//2))

    def ringing():
        # Emulator console versions use different words for an unanswered call.
        # Android's telephony state 1 is RINGING across supported API levels.
        listing = adb("emu", "gsm", "list").lower()
        if fake in listing and re.search(r"\b(?:incoming|ringing|waiting)\b", listing):
            return True
        return bool(re.search(r"\bmCallState\s*=\s*1\b", shell("dumpsys", "telephony.registry")))

    def prefs():
        return shell("run-as", pkg, "cat", "shared_prefs/sangi_call_check.xml", check=False)

    sdk = int(shell("getprop", "ro.build.version.sdk"))
    shell("pm", "clear", pkg)
    seed_linked_qa(serial)
    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    if sdk >= 33:
        shell("pm", "grant", pkg, "android.permission.POST_NOTIFICATIONS")
    shell("am", "start", "-W", "-n", pkg + "/in.sanghi.ride.Home")
    shell("cmd", "role", "add-role-holder", "--user", "0", role, pkg)
    try:
        assert "OK" in adb("emu", "gsm", "call", fake)
        state = until(lambda: prefs() if 'name="screenedAt"' in prefs() else "", "Telecom did not deliver the incoming call to Sangi")
        assert fake not in state and "holdLevel" not in state, state
        until(lambda: "sangi_call_checks" in shell("dumpsys", "notification"), "No call-check notification")
        try:
            until(ringing, "The test call never reached Android's ringing state")
        except AssertionError as exc:
            raise AssertionError(f"{exc}; modem reported {adb('emu', 'gsm', 'list')!r}") from exc
        assert "OK" in adb("emu", "gsm", "accept", fake)
        shell("am", "start", "-W", "-n", pkg + "/in.sanghi.ride.Home")
        tap("Check this call")
        tap("Share a login code, bank OTP or PIN")
        until(lambda: "share_code" in prefs() and "high" in prefs(), "Missing local high-risk assessment")
        tap("I’ve ended the call and checked independently")
        assert 'name="hold" value="true"' in prefs(), "Cleared a paid-action hold during a call"
        assert "OK" in adb("emu", "gsm", "cancel", fake)
        # The dialer may briefly take focus after disconnection.
        shell("am", "start", "-W", "--activity-clear-top", "-n", pkg + "/in.sanghi.ride.Home")
        tap("Check this call")
        tap("I’ve ended the call and checked independently")
        until(lambda: "holdLevel" not in prefs(), "Could not clear a warning after hang-up and verification")
        print("PASS Android screened an incoming call, allowed ringing, posted its check action, retained an OTP warning during the call and cleared it after hang-up.")
    finally:
        adb("emu", "gsm", "cancel", fake, check=False)
        shell("cmd", "role", "remove-role-holder", "--user", "0", role, pkg, check=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    run(parser.parse_args().serial)
