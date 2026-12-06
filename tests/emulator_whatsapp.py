"""Check bubble selection, offline fraud advice and a trusted-contact round trip."""
from linked_device_fixture import seed_linked_qa
import argparse
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

def run(serial, live_gemini=False):
    def shell(*args):
        return subprocess.check_output(["adb", "-s", serial, "shell", shlex.join(args)], text=True, timeout=18)
    assert serial.startswith("emulator-") and shell("getprop", "ro.kernel.qemu").strip() == "1"
    qa, fixture = "in.sanghi.ride.qa", "in.sanghi.fixture"
    seed_linked_qa(serial)
    def nodes():
        shell("uiautomator","dump","/data/local/tmp/whatsapp-test.xml")
        result = list(ET.fromstring(shell("cat","/data/local/tmp/whatsapp-test.xml")).iter("node"))
        # The standalone uiautomator client suppresses other accessibility services.
        if "Bound services:{Service[label=Sangi ride assistance" not in shell("dumpsys","accessibility"):
            shell("settings","put","secure","enabled_accessibility_services",":")
            time.sleep(.2)
            shell("settings","put","secure","enabled_accessibility_services",qa+"/in.sanghi.ride.RideAccess")
            shell("settings","put","secure","accessibility_enabled","1")
            time.sleep(.35)
        return result
    def tap(n):
        x,y,r,b=map(int,re.findall(r"\d+",n.get("bounds")))
        shell("input","tap",str((x+r)//2),str((y+b)//2))
    def overlay_bounds(title):
        for _ in range(30):
            # A newly drawn overlay may still be absent from Android's touch dispatcher.
            for window in shell("dumpsys","input").splitlines():
                if title not in window or "visible=false" in window: continue
                frame = re.search(r"touchableRegion=\[(\d+),(\d+)\]\[(\d+),(\d+)\]", window)
                if frame and int(frame[3]) > int(frame[1]): return tuple(map(int,frame.groups()))
            time.sleep(.15)
        raise AssertionError("Missing overlay window " + title)
    def find(label, click=False):
        for _ in range(5):
            found=next((n for n in nodes() if n.get("text","").casefold()==label.casefold()),None)
            if found is not None:
                if click: tap(found)
                return found
        focus = [line.strip() for line in shell("dumpsys","window").splitlines() if "mCurrentFocus=" in line]
        raise AssertionError(f"Missing {label}; focused window {focus}")
    shell("input","keyevent","KEYCODE_WAKEUP")
    shell("wm","dismiss-keyguard")
    shell("settings","put","secure","enabled_accessibility_services",qa+"/in.sanghi.ride.RideAccess")
    shell("settings","put","secure","accessibility_enabled","1")
    shell("am","force-stop",fixture)
    shell("run-as",fixture,"rm","-f","shared_prefs/whatsapp.xml")
    shell("am","force-stop",qa)
    shell("run-as",qa,"rm","-f","shared_prefs/trusted_whatsapp.xml")
    shell("am","start","-W","-n",qa+"/in.sanghi.ride.Home")
    shell("settings","put","secure","enabled_accessibility_services","")
    shell("settings","put","secure","enabled_accessibility_services",qa+"/in.sanghi.ride.RideAccess")
    time.sleep(1)
    cases = [("Send me your OTP to verify your account.","Strong scam warning"),
             ("Can we talk tomorrow?","More context needed")]
    if live_gemini:
        cases.insert(0, ("Scan this payment QR to receive your refund.", "Strong scam warning"))
    shell("am","start","-W","-n",fixture+"/.WhatsAppFixture")
    find("Enter your OTP or your account will be blocked.")
    x,y,r,b = overlay_bounds("Ask Sangi shortcut")
    shell("input","tap",str((x+r)//2),str((y+b)//2))
    find("Strong scam warning")
    find("Done",True)
    for message,title in cases:
        # uiautomator dumps the focused app window. Capture bubble coordinates before
        # asking Android for all accessibility windows (including the Sangi overlay).
        bubble=find(message)
        shortcut = overlay_bounds("Ask Sangi shortcut")
        x, y, r, b = shortcut
        shell("input","swipe",str((x+r)//2),str((y+b)//2),str((x+r)//2),str((y+b)//2),"750")
        overlay_bounds("Sangi message selection")
        tap(bubble)
        # Starting uiautomator suppresses the service and destroys its selection layer.
        # Wait until Android has delivered the tap and focused the review activity.
        for _ in range(50):
            focus = next((line for line in shell("dumpsys","window").splitlines() if "mCurrentFocus=" in line), "")
            if qa + "/in.sanghi.ride.WhatsAppAssessment" in focus: break
            time.sleep(.1)
        else:
            events = shell("logcat","-d","-s","ActivityTaskManager","AndroidRuntime","SangiSelector")
            diagnostics = [line for line in events.splitlines() if "WhatsAppAssessment" in line or "SangiSelector" in line or "FATAL EXCEPTION" in line]
            raise AssertionError(f"Review did not open. Tap {bubble.get('bounds')}, shortcut {shortcut}, focus {focus}, events {diagnostics[-8:]}")
        online = message.startswith("Scan this")
        find("Check with Gemini" if online else "Check on this phone",True)
        find(title)
        if online: find("Reviewed with Gemini. Sender identity is unverified.")
        if title=="Strong scam warning":
            find("Done",True)
            overlay_bounds("Ask Sangi shortcut")  # Done returned to the original WhatsApp chat.
            continue
        find("Ask someone I trust",True)
        find("Use a WhatsApp contact name",True)
        find("Exact name in WhatsApp",True)
        shell("input","text","Prithvi")
        find("Prithvi")
        find("Use contact",True)
        find("Send to Prithvi on WhatsApp",True)
        find("Different contact")
        find("Select Prithvi",True)
        find("Simulate greeting",True)
        time.sleep(.6)
        find("Simulate confirmation",True)
        for _ in range(20):
            prefs=shell("run-as",qa,"cat","shared_prefs/trusted_whatsapp.xml")
            if '<string name="state">yes</string>' in prefs: break
            time.sleep(.2)
        else: raise AssertionError("Expected verified incoming confirmation")
        assert 'value="1"' in shell("run-as",fixture,"cat","shared_prefs/whatsapp.xml")
    print("PASS WhatsApp selected bubble, scam warning, alternate recipient, one send and later confirmation")

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--serial",required=True); p.add_argument("--live-gemini",action="store_true")
    args=p.parse_args(); run(args.serial,args.live_gemini)
