"""Provision the private local development server and its scoped Android client."""

import argparse
import base64
import ipaddress
import os
import secrets
import shutil
import ssl
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".sangi-local"


def configure(host):
    address = ipaddress.ip_address(host)
    if not address.is_private or address.version != 4:
        raise ValueError("Choose a private IPv4 development address.")
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    token = LOCAL / "device-token"
    if not token.exists():
        with token.open("x") as f:
            f.write(secrets.token_urlsafe(32))
    cert = LOCAL / "cert.pem"
    if (
        not cert.exists()
        or ("IP Address", host)
        not in ssl._ssl._test_decode_cert(str(cert))["subjectAltName"]
    ):
        with tempfile.TemporaryDirectory(dir=LOCAL) as d:
            p = Path(d)
            conf = p / "openssl.cnf"
            conf.write_text(
                f"[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=Sanghi Development\n[ext]\nsubjectAltName=IP:{host},IP:127.0.0.1,DNS:localhost\nbasicConstraints=critical,CA:TRUE\nextendedKeyUsage=serverAuth\n"
            )
            subprocess.run(
                [
                    "openssl",
                    "req",
                    "-x509",
                    "-newkey",
                    "rsa:2048",
                    "-nodes",
                    "-days",
                    "365",
                    "-config",
                    str(conf),
                    "-keyout",
                    str(p / "key.pem"),
                    "-out",
                    str(p / "cert.pem"),
                ],
                check=True,
                stderr=subprocess.DEVNULL,
            )
            for name in ("key.pem", "cert.pem"):
                os.replace(p / name, LOCAL / name)
    der = ssl.PEM_cert_to_DER_cert(cert.read_text())
    (LOCAL / "android.properties").write_text(
        f"origin=https://{host}:8791\ncredential={token.read_text().strip()}\ncertificate={base64.b64encode(der).decode()}\n"
    )
    if not (ROOT / ".env").exists():
        shutil.copyfile(ROOT / ".env.example", ROOT / ".env")
    print("Configured local TLS and Android development access for", host)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    os.umask(0o077)
    configure(parser.parse_args().host)
