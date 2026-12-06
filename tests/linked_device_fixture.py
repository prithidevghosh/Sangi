"""Seed the pre-existing family link for feature tests on a disposable QA emulator."""
import subprocess


def seed_linked_qa(serial):
    pkg = "in.sanghi.ride.qa"
    adb = ["adb", "-s", serial]
    if not serial.startswith("emulator-") or subprocess.check_output(
            [*adb, "shell", "getprop", "ro.kernel.qemu"]).strip() != b"1":
        raise ValueError("A disposable emulator is required")
    subprocess.run([*adb, "shell", "am", "force-stop", pkg], check=True)
    subprocess.run([*adb, "shell", "run-as", pkg, "mkdir", "-p", "shared_prefs"], check=True)
    subprocess.run([*adb, "shell", "-T", f"run-as {pkg} sh -c 'cat > shared_prefs/family.xml'"],
                   input=b'<map><string name="member">FixtureMember00000001</string><string name="name">Fixture family</string></map>',
                   check=True)
