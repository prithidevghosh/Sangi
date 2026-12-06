"""Serve only the signed APK on a LAN address and write the matching QR image."""

import argparse
import functools
import ipaddress
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import qrcode


class Download(BaseHTTPRequestHandler):
    def __init__(self, *args, apk, **kwargs):
        self.apk = apk
        super().__init__(*args, **kwargs)

    def do_HEAD(self):
        if self.path not in ("/Sangi.apk", "/Sanghi.apk"):
            self.send_error(404)
            return False
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.android.package-archive")
        self.send_header("Content-Disposition", 'attachment; filename="Sangi.apk"')
        self.send_header("Content-Length", str(self.apk.stat().st_size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        return True

    def do_GET(self):
        if self.do_HEAD():
            with self.apk.open("rb") as body:
                shutil.copyfileobj(body, self.wfile)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--ip", required=True)
    p.add_argument("--port", type=int, default=8767)
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--qr", type=Path, required=True)
    args = p.parse_args()
    ip = ipaddress.ip_address(args.ip)
    if not ip.is_private or ip.is_unspecified or ip.version != 4:
        p.error("Use the Mac's private Wi-Fi IPv4 address.")
    if not args.apk.is_file():
        p.error("Build and sign the APK first.")
    server = ThreadingHTTPServer(
        (str(ip), args.port), functools.partial(Download, apk=args.apk)
    )
    url = f"http://{ip}:{args.port}/Sangi.apk"
    qrcode.make(url, box_size=12, border=5).save(args.qr)
    print(url, flush=True)
    server.serve_forever()
