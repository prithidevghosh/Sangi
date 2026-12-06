"""Read a development phone's private Sangi conversation timeline over ADB."""

import argparse
import json
import re
import subprocess
from pathlib import Path

FOLDER = "no_backup/voice-traces"
TRACE_FILE = re.compile(r"\d+-[0-9a-f-]{36}\.jsonl")


def timeline(lines):
    speaker, parts, started = "", [], ""
    for line in lines:
        event = json.loads(line)
        stamp, name, detail = event["time"], event["event"], event["detail"]
        if name == "transcript" and speaker == detail["speaker"]:
            parts.append(detail["text"])
            continue
        if parts:
            yield f"{started} {speaker}: {''.join(parts)}"
            parts = []
        if name == "transcript":
            speaker, started, parts = detail["speaker"], stamp, [detail["text"]]
        else:
            speaker = ""
            yield f"{stamp} {name} {json.dumps(detail, ensure_ascii=False)}"


    if parts:
        yield f"{started} {speaker}: {''.join(parts)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", help="Android serial; defaults to the USB phone")
    parser.add_argument("--list", action="store_true", help="list conversations newest first")
    parser.add_argument("--session", help="UUID printed by --list; defaults to the latest")
    args = parser.parse_args()
    adb = ["adb", "-s", args.device] if args.device else ["adb", "-d"]

    def read(*cmd):
        return subprocess.check_output(
            [*adb, "exec-out", "run-as", "in.sanghi.mobile", *cmd], text=True
        )

    files = sorted((s for s in read("ls", "-1", "no_backup").splitlines()), reverse=True)
    names = [] if "voice-traces" not in files else sorted(
        (n for n in read("ls", "-1", FOLDER).splitlines() if TRACE_FILE.fullmatch(n)), reverse=True
    )
    if args.list:
        print("\n".join(names) or "No recorded sessions yet.")
        return
    matches = [n for n in names if not args.session or n.endswith("-" + args.session + ".jsonl")]
    if not matches:
        parser.exit(message="No matching recorded session.\n")
    print(matches[0])
    content = read("cat", str(Path(FOLDER) / matches[0]))
    # A read racing a live append may see a partial final line.
    for row in timeline(content.split("\n")[:-1]):
        print(row)


if __name__ == "__main__":
    main()
