"""Check first-run pilot activation and recovery using a development build and test-only TLS."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import ssl
import subprocess
from threading import Thread
import time
from xml.etree import ElementTree as ET


class Activation(BaseHTTPRequestHandler):
    def do_POST(self):
        code = json.loads(self.rfile.read(int(self.headers["Content-Length"]))).get("code")
        accepted = (self.path == "/v1/activate" and code == "valid-test-invite"
                    and re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", self.headers.get("Authorization", "")))
        self.send_response(200 if accepted else 403)
        self.end_headers()
        self.wfile.write(json.dumps({"activated": bool(accepted)}).encode())

    def log_message(self, *args):
        pass


def exercise(serial, tls_dir):
    def adb(*args):
        return subprocess.check_output(["adb", "-s", serial, *args], text=True, timeout=20).strip()

    if not serial.startswith("emulator-") or adb("shell", "getprop", "ro.kernel.qemu") != "1":
        raise ValueError("Use a disposable emulator")
    pkg = "in.sanghi.mobile"

    def open_home():
        adb("shell", "am", "start", "-W", "-n", pkg + "/in.sanghi.ride.Home")

    def control(text, tap=False, field=False):
        for attempt in range(8):
            adb("shell", "uiautomator", "dump", "/data/local/tmp/activation.xml")
            nodes = list(ET.fromstring(adb("shell", "cat", "/data/local/tmp/activation.xml")).iter("node"))
            # A cold CI emulator can put the launcher's ANR dialog over first-run activation.
            labels = {n.get("text") for n in nodes}
            if labels.intersection({"Quickstep isn't responding", "Pixel Launcher isn't responding"}):
                close = next((n for n in nodes if n.get("package") == "android" and n.get("text") == "Close app"), None)
                if close is not None:
                    x, y, r, b = map(int, re.findall(r"\d+", close.get("bounds")))
                    adb("shell", "input", "tap", str((x+r)//2), str((y+b)//2))
                    open_home()
                    continue
            bounds = next((n.get("bounds") for n in nodes if (n.get("class") == "android.widget.EditText" if field else n.get("text", "").casefold() == text.casefold())
                           and n.get("enabled") == "true" and (not tap or n.get("clickable") == "true")), None)
            if field and attempt in (2, 5) and "Activate this phone" in labels and bounds is None:
                # A cold emulator can expose the home layout before its first tap is dispatched.
                control("Activate this phone", tap=True)
            if bounds:
                if tap:
                    x, y, right, bottom = map(int, re.findall(r"\d+", bounds))
                    adb("shell", "input", "tap", str((x + right) // 2), str((y + bottom) // 2))
                return
            time.sleep(.2)
        focus = [s.strip() for s in adb("shell", "dumpsys", "window").splitlines() if "mCurrentFocus=" in s]
        raise AssertionError(f"Missing Android control {text}; focus={focus}, visible labels={labels}")

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tls_dir / "cert.pem", tls_dir / "key.pem")
    with ThreadingHTTPServer(("127.0.0.1", 8791), Activation) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        Thread(target=server.serve_forever, daemon=True).start()
        adb("reverse", "tcp:8791", "tcp:8791")
        try:
            adb("shell", "pm", "clear", pkg)
            adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
            adb("shell", "wm", "dismiss-keyguard")
            for code in ("wrong-test-invite", "valid-test-invite"):
                open_home()
                control("Activate this phone", tap=True)
                control("Invite code", tap=True, field=True)
                adb("shell", "input", "text", code)
                control("Activate", tap=True)
                if code.startswith("wrong"):
                    control("Activate")  # Re-enabled after the rejected request.
                    adb("shell", "am", "force-stop", pkg)
            control("Talk to Sangi")
            adb("shell", "am", "force-stop", pkg)
            open_home()
            control("Talk to Sangi")
        finally:
            adb("reverse", "--remove", "tcp:8791")
            server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    parser.add_argument("--tls-dir", type=Path, required=True)
    options = parser.parse_args()
    exercise(options.serial, options.tls_dir)
