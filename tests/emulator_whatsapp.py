"""Check bubble selection, offline fraud advice and a trusted-contact round trip."""
import argparse
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

def run(serial):
    def shell(*args):
        return subprocess.check_output(["adb", "-s", serial, "shell", shlex.join(args)], text=True, timeout=18)
    assert serial.startswith("emulator-") and shell("getprop", "ro.kernel.qemu").strip() == "1"
    qa, fixture = "in.sanghi.ride.qa", "in.sanghi.fixture"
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
    def find(label, click=False):
        for _ in range(5):
            found=next((n for n in nodes() if n.get("text","").casefold()==label.casefold()),None)
            if found is not None:
                if click: tap(found)
                return found
        raise AssertionError("Missing "+label)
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
    for message,title in [("Send me your OTP to verify your account.","Strong scam warning"),
                          ("Can we talk tomorrow?","More context needed")]:
        shell("am","start","-W","-n",fixture+"/.WhatsAppFixture")
        # uiautomator dumps the focused app window. Capture bubble coordinates before
        # asking Android for all accessibility windows (including the Sangi overlay).
        bubble=find(message)
        for _ in range(20):
            data=shell("dumpsys","window","windows")
            if re.search(r"ty=(?:2032|ACCESSIBILITY_OVERLAY)",data): break
            time.sleep(.25)
        else: raise AssertionError("Missing WhatsApp overlay")
        w,h=map(int,re.findall(r"(\d+)x(\d+)",shell("wm","size"))[-1])
        shell("input","tap",str(w-52),str(h//2))
        time.sleep(.25); tap(bubble)
        find("Check on this phone",True); find(title)
        if title=="Strong scam warning":
            find("Done",True); continue
        find("Ask someone I trust",True)
        find("Use a WhatsApp contact name",True)
        shell("input","text","Prithvi"); find("Use contact",True)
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
    p=argparse.ArgumentParser(); p.add_argument("--serial",required=True); run(p.parse_args().serial)
