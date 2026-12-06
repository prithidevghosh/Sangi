"""Issue single-install pilot invitations using the operator's gcloud login."""

import argparse
import hashlib
from pathlib import Path
import secrets
import subprocess

from google.cloud import firestore
from google.oauth2.credentials import Credentials


def issue(project, count, output):
    token = subprocess.check_output(
        ["gcloud", "auth", "print-access-token"], text=True
    ).strip()
    client = firestore.Client(project=project, credentials=Credentials(token))
    invites = [secrets.token_urlsafe(18) for _ in range(count)]
    batch = client.batch()
    for code in invites:
        ref = client.collection("sangi_invites").document(
            hashlib.sha256(code.encode()).hexdigest()
        )
        batch.create(ref, {"created": firestore.SERVER_TIMESTAMP})
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with output.open("x") as file:
        output.chmod(0o600)
        file.write("\n".join(invites) + "\n")
    batch.commit()
    print(f"Created {count} invitations in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument(
        "--count", type=int, choices=range(1, 51), default=5, metavar="1-50"
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    issue(args.project, args.count, args.output)
