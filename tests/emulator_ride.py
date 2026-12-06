"""Drive two isolated Android test apps through a local Gemini Live protocol double.
Run only on a disposable emulator. Requires websockets, adb, and the qa + fixture APKs.
"""

from linked_device_fixture import seed_linked_qa
import argparse
from contextlib import contextmanager, nullcontext
import sqlite3
import sys
import tempfile
import urllib.request
from pathlib import Path
import asyncio
import base64
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET

from websockets.asyncio.server import serve

QA = "in.sanghi.ride.qa"
FIX = "in.sanghi.fixture"
SERIAL = ""
TALK_BUTTON = "Talk to Sangi"
SCENARIOS = (
    "call_hold_before_booking",
    "saved_call_before_non_ac",
    "call_warning_final_pickup",
    "youtube_playback",
    "youtube_stalled",
    "youtube_compact",
    "youtube_ad",
    "youtube_readonly",
    "youtube_routine",
    "success",
    "youtube_to_uber",
    "ac_booking",
    "bike_booking",
    "bike_final_pickup",
    "xl_booking",
    "duplicate_fare_header",
    "visible_fares_unbound",
    "fare_change",
    "compare_fares",
    "fare_retry",
    "fare_during_dropoff",
    "fare_already_open",
    "replace_stale_dropoff",
    "wrong_address",
    "decline",
    "missing_pickup",
    "current_location_off",
    "nested_home_pickup",
    "current_location_fix",
    "current_location_fused",
    "uncertain",
    "stale_checkpoint",
    "multi_step",
    "pickup_pin_change",
    "pickup_pin_decline",
    "unsupported_ui",
    "numeric_reply",
)
QUIET_AUDIO = base64.b64encode(b"\0" * 1920).decode()


def adb(*args):
    return subprocess.check_output(["adb", "-s", SERIAL, *args], text=True).strip()


def shell(*args):
    return adb("shell", *args)


@contextmanager
def indoor_location_providers():
    # On this disposable emulator, supply only a fused estimate. A fresh GPS cache
    # from the preceding scenario would otherwise hide the original regression.
    op = shell("appops", "get", "com.android.shell", "android:mock_location")
    mode = re.search(r"MOCK_LOCATION: (\w+)", op)
    installed = []
    shell("appops", "set", "com.android.shell", "android:mock_location", "allow")
    try:
        for provider in ("gps", "network", "fused"):
            shell("cmd", "location", "providers", "add-test-provider", provider)
            installed.append(provider)
        shell("cmd", "location", "providers", "set-test-provider-enabled", "fused", "true")
        yield
    finally:
        for provider in reversed(installed):
            shell("cmd", "location", "providers", "remove-test-provider", provider)
        shell("appops", "set", "com.android.shell", "android:mock_location", mode[1] if mode else "default")



def open_test_app():
    shell("am", "start", "-W", "-n", QA + "/in.sanghi.ride.Home")


def tap_text(text):
    for attempt in range(3):
        shell("uiautomator", "dump", "/sdcard/window.xml")
        xml = adb("exec-out", "cat", "/sdcard/window.xml")
        root = ET.fromstring(xml)
        for node in root.iter("node"):
            if text.casefold() in (
                node.get("text", "").casefold(),
                node.get("content-desc", "").casefold(),
            ):
                x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
                if text == TALK_BUTTON:
                    shell(
                        "settings",
                        "put",
                        "secure",
                        "enabled_accessibility_services",
                        QA + "/in.sanghi.ride.RideAccess",
                    )
                    shell("settings", "put", "secure", "accessibility_enabled", "1")
                    for attempt in range(12):
                        if (
                            "Bound services:{Service[label=Sangi ride assistance"
                            in shell("dumpsys", "accessibility")
                        ):
                            break
                        if attempt == 4:
                            shell(
                                "settings",
                                "put",
                                "secure",
                                "enabled_accessibility_services",
                                ":",
                            )
                            time.sleep(0.5)
                            shell(
                                "settings",
                                "put",
                                "secure",
                                "enabled_accessibility_services",
                                QA + "/in.sanghi.ride.RideAccess",
                            )
                        time.sleep(0.3)
                    else:
                        raise AssertionError(
                            "Android did not bind QA accessibility service"
                        )
                shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
                return
        time.sleep(0.25)
    raise AssertionError(f"Missing UI control {text!r}: {xml}")


def raise_checklist_warning():
    # Keep the same fare/pin screen visible. Android versions differ in whether
    # launching the fixture a second time restores it or creates a new activity.
    # emulator_call.py separately exercises the real checklist and Telecom UI.
    sent = shell("am", "broadcast", "--receiver-foreground", "-n", QA + "/in.sanghi.ride.FixtureCallWarning")
    assert "Broadcast completed" in sent, sent
    assert "warningEvent" in shell("run-as", QA, "cat", "shared_prefs/sangi_call_check.xml")


def counts():
    xml = (
        shell("run-as", FIX, "cat", "shared_prefs/Fixture.xml")
        if "Fixture.xml" in shell("run-as", FIX, "ls", "shared_prefs")
        else ""
    )
    match = re.search(r'name="requests" value="(\d+)"', xml)
    return int(match[1]) if match else 0


def prepare(case, first):
    # Every case models a fresh rider; the restart scenario within a case preserves both checkpoints.
    with sqlite3.connect(TEST_DB) as db:
        db.execute("DELETE FROM bookings")
        db.execute("DELETE FROM youtube_routines")
        if case == "stale_checkpoint":
            db.execute("INSERT INTO bookings VALUES (?, ?)", ("emulator", "legacy-tap"))
    shell("settings", "put", "secure", "enabled_accessibility_services", ":")
    time.sleep(0.4)
    shell("am", "force-stop", QA)
    # Clear only these dedicated test packages, never user or production app data.
    if first:
        shell("pm", "clear", QA)
        seed_linked_qa(SERIAL)
    else:
        shell("run-as", QA, "rm", "-f", "shared_prefs/ride.xml", "shared_prefs/sangi_call_check.xml")
    if case == "saved_call_before_non_ac":
        # An older Realme build recorded a manual report without a screened call.
        # Preserve that history through a completely independent Non AC Saver ride.
        shell("run-as", QA, "mkdir", "-p", "shared_prefs")
        subprocess.run(["adb", "-s", SERIAL, "shell", "-T",
                        f"run-as {QA} sh -c 'cat > shared_prefs/sangi_call_check.xml'"],
                       input=b'<map><boolean name="hold" value="true"/><string name="holdLevel">high</string>'
                             b'<string name="report">threatened_payment</string><long name="reportedAt" value="1000"/></map>', check=True)
    if case == "stale_checkpoint":
        shell("run-as", QA, "mkdir", "-p", "shared_prefs")
        subprocess.run(["adb", "-s", SERIAL, "shell", "-T",
                        f"run-as {QA} sh -c 'cat > shared_prefs/ride.xml'"],
                       input=b'<map><boolean name="pending" value="true"/></map>', check=True)
    shell("pm", "clear", FIX)
    shell("pm", "grant", QA, "android.permission.RECORD_AUDIO")
    if case == "current_location_fused":
        shell("run-as", QA, "mkdir", "-p", "no_backup")
        shell("run-as", QA, "touch", "no_backup/voice-debug.enabled")
    # Set the isolated fixture's starting conditions before its first Activity opens.
    # Android can discard launch extras when another task quickly becomes foreground.
    flags = {
        "legacyWarningRide": case == "saved_call_before_non_ac",
        "bikeBooking": case in {"bike_booking", "bike_final_pickup"},
        "xlBooking": case == "xl_booking",
        "acBooking": case in {"saved_call_before_non_ac", "ac_booking", "xl_booking", "bike_booking", "bike_final_pickup", "duplicate_fare_header", "visible_fares_unbound"},
        "duplicateHeader": case in {"bike_booking", "bike_final_pickup", "duplicate_fare_header", "visible_fares_unbound"},
        "hideFareRoute": case == "visible_fares_unbound",
        "refinedPickup": case in {"bike_final_pickup", "call_warning_final_pickup", "saved_call_before_non_ac", "xl_booking", "pickup_pin_change", "pickup_pin_decline"},
        "nestedHome": case == "nested_home_pickup",
        "multi": case == "multi_step",
        "compareFares": case in {"compare_fares", "fare_retry"},
        "loadingFares": case == "fare_retry",
        "needsBranch": case == "fare_during_dropoff",
        "dropAlreadySet": case in {"fare_already_open", "replace_stale_dropoff"},
        "staleAirport": case == "replace_stale_dropoff",
        "missingPickup": case == "missing_pickup",
        "unknown": case == "uncertain",
    }
    root = ET.Element("map")
    for flag, enabled in flags.items():
        ET.SubElement(root, "boolean", name=flag, value=str(enabled).lower())
    shell("run-as", FIX, "mkdir", "-p", "shared_prefs")
    subprocess.run(
        [
            "adb",
            "-s",
            SERIAL,
            "shell",
            "-T",
            f"run-as {FIX} sh -c 'cat > shared_prefs/scenario.xml'",
        ],
        input=ET.tostring(root),
        check=True,
    )
    stored = ET.fromstring(shell("run-as", FIX, "cat", "shared_prefs/scenario.xml"))
    assert {n.get("name"): n.get("value") == "true" for n in stored} == flags
    open_test_app()
    tap_text(TALK_BUTTON)


async def exercise(ws, case):
    setup = json.loads(await ws.recv())["setup"]
    assert setup["model"] == "projects/fixture/locations/us-central1/publishers/google/models/gemini-3.8-live"
    assert (
        "inputAudioTranscription" in setup and setup["tools"][0]["functionDeclarations"]
    )
    await ws.send(json.dumps({"setupComplete": {}}))

    async def send(packet):
        await ws.send(json.dumps(packet, ensure_ascii=False))

    received = 0

    async def response():
        nonlocal received
        async with asyncio.timeout(28):
            while True:
                msg = json.loads(await ws.recv())
                if "audio" in msg.get("realtimeInput", {}):
                    assert (
                        msg["realtimeInput"]["audio"]["mimeType"]
                        == "audio/pcm;rate=16000"
                    )
                    received += 1
                if "toolResponse" in msg:
                    return msg["toolResponse"]["functionResponses"][0]["response"]

    async def user(text):
        await send({"serverContent": {"inputTranscription": {"text": text}}})

    async def spoken_question():
        await send(
            {
                "serverContent": {
                    "outputTranscription": {"text": "fixture question"},
                    "modelTurn": {
                        "parts": [
                            {
                                "inlineData": {
                                    "mimeType": "audio/pcm;rate=24000",
                                    "data": QUIET_AUDIO,
                                }
                            }
                        ]
                    },
                    "turnComplete": True,
                }
            }
        )
        await asyncio.sleep(0.28)

    async def tool(name, args, ident):
        await send(
            {"toolCall": {"functionCalls": [{"id": ident, "name": name, "args": args}]}}
        )
        return await response()

    if case == "youtube_routine":
        await user("Play music")
        assert (await tool("youtube", {"action": "play", "query": "evening raag"}, "pick"))["state"] == "playing"
        await user("Remember this channel as mera satsang")
        saved = await tool("youtube", {"action": "teach_routine", "phrase": "mera satsang"}, "teach")
        assert saved.get("state") == "routine_saved", saved
        await user("Mera satsang lagao")
        play = await tool("youtube", {"action": "play_routine", "phrase": "mera satsang"}, "recall")
        assert (play.get("state"), play.get("title")) == ("playing", "Taught channel – second performance"), play
        return received

    if case == "youtube_readonly":
        for screen, state in (("hidden_player_controls", "video_opened"), ("failed_player", "youtube_unverified")):
            shell("am", "force-stop", FIX)  # Recreate the fixture for the next player screen.
            shell("am", "start", "-W", "-n", FIX + "/.VideoFixture", "--es", "query", screen)
            await user("What is playing on YouTube?")
            result = await tool("youtube", {"action": "status"}, screen)
            assert result.get("state") == state, result
        return received

    if case == "youtube_ad":
        await user("Play a song")
        selected = await tool("youtube", {"action": "play", "query": "evening music"}, "select-during-preroll")
        assert selected.get("state") == "ad_before_video", selected
        assert selected.get("title") == "evening music – first performance", selected
        return received

    if case == "youtube_compact":
        await user("Play compact results on YouTube")
        first = await tool("youtube", {"action": "play", "query": "compact results"}, "compact-play")
        assert (first.get("state"), first.get("title")) == ("playing", "Morning - Raag"), first
        for action, state, title in (("pause", "paused", "Morning - Raag"),
                                     ("resume", "playing", "Morning - Raag"),
                                     ("next", "playing", "Evening - Raag"),
                                     ("previous", "playing", "Morning - Raag")):
            await user(action)
            result = await tool("youtube", {"action": action}, "compact-" + action)
            assert (result.get("state"), result.get("title")) == (state, title), result
        assert counts() == 0
        return received

    if case in {"youtube_playback", "youtube_stalled"}:
        query = "শান্ত ভজন" if case == "youtube_playback" else "quiet fixture"
        expected = query + " – first performance"
        await user("Search YouTube for " + query)
        rows = await tool("youtube", {"action": "search", "query": query}, "video-search")
        assert rows.get("titles") == [expected, query + " – second performance"], rows
        if case == "youtube_playback":
            await user("Play the second one")
            second = await tool("youtube", {"action": "choose", "number": 2}, "video-choose")
            assert (second["state"], second["title"]) == ("playing", query + " – second performance"), second
        await user("Play " + query)
        result = await tool("youtube", {"action": "play", "query": query}, "video-play")
        assert result.get("title") == expected, result
        if case == "youtube_stalled":
            assert result["state"] == "video_opened", result
        else:
            assert result["state"] == "playing", result
            for action, state, title in (("pause", "paused", expected), ("status", "paused", expected),
                                         ("resume", "playing", expected),
                                         ("next", "playing", query + " – second performance"),
                                         ("previous", "playing", expected)):
                await user(action)
                observed = await tool("youtube", {"action": action}, "video-" + action)
                assert (observed.get("state"), observed.get("title")) == (state, title), observed
            await user("Find bhajans")
            await tool("youtube", {"action": "search", "query": "bhajans"}, "video-stale-search")
            shell("am", "start", "-W", "-n", FIX + "/.VideoFixture", "--es", "query", "bhajans",
                  "--ez", "reverseResults", "true")
            await user("Play number two")
            stale = await tool("youtube", {"action": "choose", "number": 2}, "video-stale-choice")
            assert stale.get("ok") is False and stale.get("state") == "youtube_unverified", stale
        assert counts() == 0
        return received

    if case == "youtube_to_uber":
        await user("Play a morning bhajan")
        media = await tool("youtube", {"action": "play", "query": "morning bhajan"}, "before-ride")
        assert media.get("state") == "playing", media
        # YouTube and Uber share this test APK. Close only the stand-in video
        # Activity so Android's launcher can now open its other, ride Activity.
        shell("input", "keyevent", "KEYCODE_BACK")
        await asyncio.sleep(0.3)

    if case in {"restart_after_current_location_off", "restart_after_success", "restart_after_uncertain"}:
        expected = {"restart_after_current_location_off": "quote_only", "restart_after_success": "driver_assigned",
                    "restart_after_uncertain": "UNCERTAIN"}[case]
        count = 0 if case == "restart_after_current_location_off" else 1
        for attempt in range(2):
            await user("Did I book the ride or only check the fare?")
            status = await tool("ride_status", {}, "reopened-status-" + str(attempt))
            assert status["state"] == expected and counts() == count, status
        if case != "restart_after_uncertain":
            return received
        await user("Please book it again")
        decision = await tool(
            "set_ride_destination", {"address": "Blue Peacock Library"}, "new-session"
        )
        assert decision.get("state") in {"unknown_ride_status", "choose_destination", "need_pickup"}, (
            decision
        )
        assert counts() == 1
        await user("There is no pending ride. Start a new ride from here.")
        fresh = await tool("start_current_pickup", {"previous_ride_inactive":True}, "fresh-ride")
        assert fresh.get("state") == "need_destination_from_here" and counts() == 1, fresh
        return received

    if case in {"nested_home_pickup", "current_location_off", "current_location_fix", "current_location_fused", "fare_during_dropoff", "fare_already_open", "replace_stale_dropoff"}:
        old_mode = shell("settings", "get", "secure", "location_mode")
        location_on = case in {"current_location_fix", "current_location_fused"}
        shell("cmd", "location", "set-location-enabled", str(location_on).lower())
        if location_on:
            for accuracy in ("COARSE", "FINE"):
                shell("pm", "grant", QA, f"android.permission.ACCESS_{accuracy}_LOCATION")

        async def send_fix():
            while True:
                if case == "current_location_fused":
                    shell("cmd", "location", "providers", "set-test-provider-location", "fused",
                          "--location", "12.9716,77.5946", "--accuracy", "95")
                else:
                    adb("emu", "geo", "fix", "77.5946", "12.9716")
                await asyncio.sleep(0.5)

        feed = asyncio.create_task(send_fix()) if location_on else None
        try:
            if location_on:
                await user("मेरे को करंट लोकेशन से पिक अप कीजिए, लाइब्रेरी जाना है")
                search = {"address": "Blue Peacock Library", "use_current_pickup": True}
            else:
                await user("mere ko current location se pick up kijiye")
                opened = await tool("start_current_pickup", {}, "open")
                assert opened["state"] == "need_destination_from_here", opened
                await spoken_question()
                destination = "Airport" if case == "replace_stale_dropoff" else "Blue Peacock Library"
                await user(destination)
                search = {"address": destination}
            prompt = await tool("set_ride_destination", search, "current")
            if prompt["state"] == "need_pickup":
                assert not location_on and "off" in prompt["instruction"], prompt
                await spoken_question()
                await user("Lake Road")
                pickup = await tool("search_pickup", {"ticket": prompt["ticket"], "address": "Lake Road"}, "landmark")
                assert pickup["pickup_options"] == ["Lake Road · Bengaluru"], pickup
            else:
                assert location_on and prompt["state"] == "choose_pickup", prompt
                pickup = prompt
            expected_pickup = pickup["pickup_options"][0].split(" · ")[0]
            await spoken_question()
            await user("हाँ")
            pick_args = {"ticket": pickup["ticket"], "number": 1}
            if case == "fare_during_dropoff":
                await send({"toolCall": {"functionCalls": [{"id": "confirm", "name": "confirm_pickup", "args": pick_args}]}})
                await asyncio.sleep(2)
                await user("Kitna fare hai?")
                await send({"toolCall": {"functionCalls": [{"id": "prices", "name": "list_ride_fares", "args": {}}]}})
                for _ in range(2):
                    failed = await response()
                    assert failed.get("pickupKept") and failed.get("waitingFor") == "address_matches", failed
                await spoken_question()
                await user("Blue Peacock Library Central Branch")
                options = await tool("set_ride_destination", {"address": "Blue Peacock Library Central Branch"}, "refine")
                assert options["state"] == "choose_destination", options
                await spoken_question()
                await user("first one")
                result = await tool("confirm_destination", {"ticket": options["ticket"], "number": 1}, "drop")
                assert result["fares"]["Uber Go"] == "₹184" and result["pickup"] == expected_pickup, result
                assert counts() == 0
                return received
            options = await tool("confirm_pickup", pick_args, "confirm")
            if case == "replace_stale_dropoff":
                for expected in ("Airport", "Bengaluru International Airport"):
                    assert options["state"] == "choose_destination" and options["options"] == [
                        "Kempegowda International Airport · Terminal 1, Bengaluru",
                        "Kempegowda International Airport · Terminal 2, Bengaluru",
                    ], options
                    await spoken_question()
                    if expected == "Airport":
                        await user("Nahi, Bengaluru International Airport")
                        options = await tool("set_ride_destination", {"address": "Bengaluru International Airport",
                                             "use_current_pickup": True}, "correct-drop")
                await user("second one")
                review = await tool("confirm_destination", {"ticket": options["ticket"], "number": 2}, "pick-airport")
                assert review["destination"] == options["options"][1] and review["pickup"] == expected_pickup, review
                await spoken_question()
                await user("Actually, use Terminal One")
                refined = await tool("set_ride_destination", {"address": "Airport Terminal 1"}, "replace-review")
                assert refined["state"] == "choose_destination" and refined["options"] == [
                    "Kempegowda International Airport · Terminal 1, Bengaluru"], refined
                await spoken_question()
                await user("first")
                final = await tool("confirm_destination", {"ticket": refined["ticket"], "number": 1}, "pick-terminal")
                assert final["fare"] == "₹184" and final["destination"] == refined["options"][0], final
                assert final["pickup"] == expected_pickup and counts() == 0
                return received
            if case == "fare_already_open":
                assert options.get("options") == ["Blue Peacock Library · Central branch"], options
                await spoken_question()
                await user("Yes, that branch")
                review = await tool("confirm_destination", {"ticket": options["ticket"], "number": 1}, "displayed")
                assert review["fare"] == "₹184" and review["pickup"] == expected_pickup and counts() == 0, review
                return received
        finally:
            if feed:
                feed.cancel()
                await asyncio.gather(feed, return_exceptions=True)
            shell("settings", "put", "secure", "location_mode", old_mode)
    else:
        search = {"address": "Blue Peacock Library"}
        if case == "saved_call_before_non_ac":
            await user("What did I report about my earlier call?")
            advice = await tool("check_recent_call", {}, "past-warning")
            assert advice["state"] == "call_assessed" and advice["warningOpen"], advice
            assert not advice["activeCall"] and not advice["paymentHold"], advice
        if case in {"compare_fares", "fare_retry"}:
            await user("लाइब्रेरी के लिए बाइक और सेडान का किराया कितना है?")
            search["fare_only"] = True
        else:
            await user("Book a ride to the Blue Peacock Library")
        options = await tool("set_ride_destination", search, "search")
    assert options.get("state") == "choose_destination", options
    assert options["options"] == [
        ("Blue Peacock Library North Gate" if case in {"ac_booking", "xl_booking", "saved_call_before_non_ac"} else "Blue Peacock Library") + " · North Gate, Bengaluru",
        ("Blue Peacock Library South Gate" if case in {"ac_booking", "xl_booking", "saved_call_before_non_ac"} else "Blue Peacock Library") + " · South Gate, Bengaluru",
    ], options
    if case == "wrong_address":
        shell(
            "am",
            "broadcast",
            "-a",
            FIX + ".CHANGE",
            "-p",
            FIX,
            "--ez",
            "replace",
            "true",
        )
        await asyncio.sleep(0.4)
    await spoken_question()
    if case == "duplicate_fare_header":
        await user("Blue Peacock Library")
        clarify = await tool("confirm_destination", {"ticket": options["ticket"], "number": 2}, "repeated-title")
        assert clarify["state"] == "choose_destination" and counts() == 0, clarify
        await spoken_question()
        await user("First wala")
    else:
        await user("दूसरा पता")
    quote = await tool(
        "confirm_destination", {"number": 1 if case == "duplicate_fare_header" else 2, "ticket": options["ticket"]}, "pick"
    )
    if case == "visible_fares_unbound":
        assert quote.get("displayOnly") and "ticket" not in quote, quote
        assert quote["fares"] == {"Uber Go AC": "₹184", "Non AC Saver": "₹170"}, quote
        await spoken_question()
        await user("Yes, book the Uber Go AC")
        refused = await tool("book_ride", {"ticket": options["ticket"]}, "unbound-booking")
        assert not refused["ok"] and counts() == 0, refused
        return received
    if case in {"ac_booking", "duplicate_fare_header", "bike_booking", "bike_final_pickup", "xl_booking", "saved_call_before_non_ac"}:
        assert quote["state"] == "choose_vehicle", quote
        await spoken_question()
        await send({"serverContent":{"modelTurn":{"parts":[{"inlineData":{
            "mimeType":"audio/pcm;rate=24000","data":base64.b64encode(bytes(96000)).decode()}}]}}})
        await asyncio.sleep(0.12)
        await send({"serverContent":{"interrupted":True}})
        bike = case in {"bike_booking", "bike_final_pickup"}
        vehicle = "bike" if bike else {"xl_booking": "UberXL", "saved_call_before_non_ac": "Non AC Saver"}.get(case, "Uber Go AC")
        await user("Bike Saver book kar do bas." if bike else vehicle + " बुक कर दो")
        quote = await tool("choose_ride_vehicle", {"ticket": quote["ticket"], "vehicle": vehicle}, "vehicle")
        if bike:
            assert quote["vehicle"] == "Bike Saver" and counts() == 0, quote
    if case == "fare_retry":
        assert not quote["ok"] and counts() == 0, quote
        shell("am", "broadcast", "-a", FIX + ".CHANGE", "-p", FIX, "--ez", "faresReady", "true")
        await spoken_question()
        await user("Read the fares again")
        fresh = await tool("list_ride_fares", {}, "retry-prices")
        assert fresh["fares"]["Uber Moto"] == "₹74" and fresh["fares"]["Go Sedan"] == "₹280", fresh
        assert counts() == 0
        return received
    if case == "compare_fares":
        assert quote["state"] == "choose_vehicle", quote
        assert quote["fares"] == {"Auto": "₹125", "Uber Go": "₹210", "Premier": "₹310",
                                  "Uber Moto": "₹74", "Go Sedan": "₹280"}, quote
        for wanted, label in [("bike", "Uber Moto"), ("sedan", "Go Sedan")]:
            await spoken_question()
            await user("I would like the " + wanted)
            reviewed = await tool("choose_ride_vehicle", {"ticket": quote["ticket"], "vehicle": wanted}, wanted)
            assert reviewed["state"] == "review" and reviewed["vehicle"] == label, reviewed
            await spoken_question()
            await user("What are the other prices?")
            quote = await tool("list_ride_fares", {}, "refresh-" + wanted)
            assert quote["fares"][label] == reviewed["fare"], quote
            assert counts() == 0
        return received
    if case in ("wrong_address", "missing_pickup"):
        assert not quote["ok"] and counts() == 0, quote
        return received
    assert (
        quote["state"] == "review"
        and quote["fare"] == {"bike_booking": "₹136.73", "bike_final_pickup": "₹136.73", "xl_booking": "₹563.12", "saved_call_before_non_ac": "₹216.68"}.get(case, "₹184")
        and ("North Gate" if case == "duplicate_fare_header" else "South Gate") in quote["destination"]
    ), quote
    if case in {"current_location_off", "current_location_fix", "current_location_fused"}:
        assert quote["pickup"] == expected_pickup and counts() == 0, quote
        if case == "current_location_off":
            return received
    # A model emitting a booking tool without a fresh rider turn must have no effect.
    premature = await tool("book_ride", {"ticket": quote["ticket"]}, "premature")
    assert not premature["ok"] and counts() == 0, premature
    await spoken_question()
    if case == "decline":
        await user("No, stop")
        rejected = await tool(
            "book_ride", {"ticket": quote["ticket"]}, "invalid-positive"
        )
        assert not rejected["ok"] and counts() == 0, rejected
        await tool("stop_task", {}, "stop")
        return received
    if case == "unsupported_ui":
        shell("input", "keyevent", "KEYCODE_HOME")
        await asyncio.sleep(0.35)
    if case == "fare_change":
        shell(
            "am", "broadcast", "-a", FIX + ".CHANGE", "-p", FIX, "--ei", "price", "220"
        )
        await asyncio.sleep(0.35)
    if case == "call_hold_before_booking":
        # A report arriving after the quote invalidates the earlier confirmation.
        raise_checklist_warning()
    if case == "numeric_reply":
        await user("২০")
        gate = await tool("book_ride", {"ticket": quote["ticket"]}, "reject-number")
        assert not gate["ok"] and gate["booking_status"] == "not_requested" and counts() == 0, gate
        quote = gate
        await spoken_question()
        await user("हां, कर दीजिए।")
    else:
        await user({"bike_booking": "Book the bike", "xl_booking": "हां जी, बुक कर दो।"}.get(case, "हाँ"))
    if case == "youtube_to_uber":
        shell("am", "start", "-W", "-n", FIX + "/.FocusInterruption")
        await asyncio.sleep(0.8)
        repeated = await tool("book_ride", {"ticket": quote["ticket"]}, "old-audio")
        assert repeated.get("state") == "review" and repeated.get("ticket") != quote["ticket"], repeated
        assert repeated["fare"] == quote["fare"] and counts() == 0, repeated
        quote = repeated
        await spoken_question()
        await user("Yes")
    result = await tool("book_ride", {"ticket": quote["ticket"]}, "booking")
    if case == "call_hold_before_booking":
        assert result.get("state") == "review" and result["ticket"] != quote["ticket"] and counts() == 0, result
        await spoken_question()
        await user("हाँ, बुक कर दो।")
        result = await tool("book_ride", {"ticket": result["ticket"]}, "after-call-warning")
    if case == "saved_call_before_non_ac":
        assert 'name="hold" value="true"' in shell("run-as", QA, "cat", "shared_prefs/sangi_call_check.xml")
    if case in {"multi_step", "bike_final_pickup", "call_warning_final_pickup", "pickup_pin_change", "pickup_pin_decline", "xl_booking", "saved_call_before_non_ac"}:
        assert result["state"] == "final_pickup" and "Lake Road Gate 2" in result["question_to_ask"], result
        ticket = result["ticket"]
        early = await tool("confirm_pickup_spot", {"ticket":ticket}, "too-early")
        assert not early["ok"] and counts() == 0, early
        await spoken_question()
        if case == "call_warning_final_pickup":
            raise_checklist_warning()
            await user("हाँ")
            renewed = await tool("confirm_pickup_spot", {"ticket": ticket}, "interrupted-spot")
            assert renewed["state"] == "final_pickup" and renewed["ticket"] != ticket and counts() == 0, renewed
            ticket = renewed["ticket"]
            await spoken_question()
        if case == "pickup_pin_decline":
            await user("नहीं")
            declined = await tool("confirm_pickup_spot", {"ticket":ticket}, "declined-spot")
            assert not declined["ok"] and counts() == 0, declined
            return received
        if case == "pickup_pin_change":
            assert result["pin"] == "Lake Road", result
            shell("am", "broadcast", "-a", FIX + ".CHANGE", "-p", FIX, "--ez", "movePin", "true")
            await asyncio.sleep(0.35)
            await user("yes")
            moved = await tool("confirm_pickup_spot", {"ticket":ticket}, "moved")
            assert moved["state"] == "final_pickup" and moved["pin"] == "Park Road" and counts() == 0, moved
            assert moved["ticket"] != ticket
            ticket = moved["ticket"]
            await spoken_question()
        answer = {"bike_final_pickup": "हां, सही है, बुक कर दो।", "multi_step": "हां, सही है।"}.get(case, "हाँ")
        await user(answer)
        result = await tool("confirm_pickup_spot", {"ticket":ticket}, "confirm-spot")
    if case == "unsupported_ui":
        assert not result["ok"] and counts() == 0, result
        return received
    if case == "fare_change":
        assert result["fare"] == "₹220" and not result["ok"] and counts() == 0, result
        await spoken_question()
        await user("Yes")
        result = await tool("book_ride", {"ticket": result["ticket"]}, "renewed")
    if case == "uncertain":
        assert result["state"] == "UNCERTAIN" and counts() == 1, result
        await spoken_question()
        await user("Try again")
        next_result = await tool(
            "set_ride_destination", {"address": "Blue Peacock Library"}, "retry"
        )
        assert not next_result["ok"] and counts() == 1, next_result
    else:
        assert (
            result["state"] in ("searching_driver", "driver_assigned") and counts() == 1
        ), result
        if case in {"success", "ac_booking", "xl_booking", "saved_call_before_non_ac"}:
            duplicate = await tool("book_ride", {"ticket": quote["ticket"]}, "booking")
            if case in {"xl_booking", "saved_call_before_non_ac"}:
                assert duplicate["state"] == "final_pickup" and counts() == 1, duplicate
            else:
                assert duplicate == result and counts() == 1, duplicate
            if case in {"ac_booking", "xl_booking", "saved_call_before_non_ac"}:
                # The rider stays silent. The backend should announce assignment on its own.
                await spoken_question()
                async with asyncio.timeout(15):
                    while True:
                        msg = json.loads(await ws.recv())
                        notice = msg.get("realtimeInput", {}).get("text", "")
                        if "driver_assigned" in notice:
                            assert all(part in notice for part in ("Asha", "White Swift Dzire", "KA 01 AB 2345", "4 minutes"))
                            assert "9876" not in notice and counts() == 1
                            break
            else:
                await asyncio.sleep(2.7)
            status = await tool("ride_status", {}, "status")
            assert status["state"] == "driver_assigned", status
            assert status["details"] == {"driver":"Asha", "car":"White Swift Dzire",
                                         "plate":"KA 01 AB 2345", "eta":"4 minutes"}, status
    assert received > 0
    return received


async def run(cases):
    completed = asyncio.Queue()
    current = ""

    async def handler(ws):
        try:
            await completed.put((await exercise(ws, current), None))
        except Exception as e:  # noqa: BLE001 - report the server task exception to the test runner.
            await completed.put((0, e))

    shell("input", "keyevent", "KEYCODE_WAKEUP")
    shell("wm", "dismiss-keyguard")
    shell("svc", "power", "stayon", "true")
    adb("reverse", "tcp:8790", "tcp:8790")

    def reopen_sangi():
        shell("settings", "put", "secure", "enabled_accessibility_services", ":")
        time.sleep(0.5)
        shell("am", "force-stop", QA)
        open_test_app()
        tap_text(TALK_BUTTON)

    async with serve(handler, "127.0.0.1", 8786):
        for index, current in enumerate(cases):
            if current == "current_location_fused" and int(shell("getprop", "ro.build.version.sdk")) < 31:
                print("SKIP current_location_fused (requires Android 12+)", flush=True)
                continue
            providers = indoor_location_providers() if current == "current_location_fused" else nullcontext()
            with providers:
                await asyncio.to_thread(prepare, current, index == 0)
                n, err = await asyncio.wait_for(completed.get(), 65)
                if err:
                    raise err
                if current == "current_location_fused":
                    folder = "no_backup/voice-traces"
                    latest = max(shell("run-as", QA, "ls", folder).splitlines())
                    events = [json.loads(line) for line in shell("run-as", QA, "cat", folder + "/" + latest).splitlines()]
                    assert any(e["event"] == "pickup_location" and e["detail"]["phase"] == "nearby_estimate"
                               and e["detail"]["source"] == "fused" for e in events)
                print(f"PASS {current} ({n} microphone frames received)", flush=True)
            if current in {"success", "current_location_off", "uncertain"}:
                current = "restart_after_" + current
                await asyncio.to_thread(reopen_sangi)
                n, err = await asyncio.wait_for(completed.get(), 40)
                if err:
                    raise err
                print(
                    f"PASS {current} (status checks preserved request count)", flush=True
                )
            shell("settings", "put", "secure", "enabled_accessibility_services", ":")
            await asyncio.sleep(0.6)
            shell("am", "force-stop", QA)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", required=True)
    ap.add_argument("cases", nargs="*")
    args = ap.parse_args()
    SERIAL = args.serial
    assert SERIAL.startswith("emulator-") and shell("getprop", "ro.kernel.qemu") == "1"
    assert all(c in SCENARIOS for c in args.cases)
    with tempfile.TemporaryDirectory() as folder:
        TEST_DB = str(Path(folder) / "rides.sqlite3")
        server = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).parent / "backend/fixture_server.py"),
                TEST_DB,
            ]
        )
        try:
            for _ in range(60):
                if server.poll() is not None:
                    raise RuntimeError("Fixture API failed to start")
                try:
                    with urllib.request.urlopen(
                        "http://127.0.0.1:8790/healthz", timeout=0.5
                    ):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Fixture API did not respond")
            asyncio.run(run(args.cases or SCENARIOS))
        finally:
            server.terminate()
            server.wait(8)
