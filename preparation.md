# Sanghi for Android · Uber by voice

## Delivery goal

An older adult should be able to say an arbitrary destination in their preferred language, hear the actual addresses Uber suggests, choose the right branch, hear the pickup and fare, and authorise a ride by voice. The first build targets this one task on an Android phone with the Uber rider app installed. The test of success is the state Uber displays after the booking action. A successful accessibility click alone proves only that Android accepted a click.

## Install and first conversation

### Expo development build · recommended for UI iteration

**First use.** Put the Mac and Android 11+ phone on the same trusted Wi-Fi. On the phone, enable Developer options, then choose **Wireless debugging → Pair device with QR code**. Scan the private **Sanghi-Expo-setup.png** on the Mac. The pairing helper installs the signed development APK and immediately opens the Sanghi project in the Expo client. This installs a separate development app with package ID `in.sanghi.mobile`. It needs its own first-time Gemini key, microphone permission and **Sanghi ride assistance** permission. Only pair your own development phone. You can revoke the Mac under Wireless debugging → Paired devices.

**Later sessions.** The actual Expo project QR is **Sanghi-Expo.png**. It contains a development-client deep link to Metro on this Mac. With the custom client installed, open that link on Android or pick the recent Sanghi project in its dev launcher. Once connected, saving [App.js](mobile/App.js) refreshes the running interface. The APK and its saved key stay in place. Native Java/Kotlin, dependencies, resource, permission or manifest changes require rebuilding and reinstalling the development client. Use the project QR again if Metro restarts at a different address. Wireless debugging is only needed to install or update native builds.

**Architecture.** The React Native screen owns the visible ride ticket, controls and status. [SanghiRideModule.kt](mobile/modules/sanghi-ride/android/src/main/java/in/sanghi/ride/SanghiRideModule.kt) exposes status, start, stop and the native Settings dialog, plus the original route illustration. The shared foreground service maintains the Gemini connection while Uber is open. The JS bundle receives the presence of a key, and the native secure dialog and Keystore handle the key itself. The module compiles the original ride controller, accessibility service, confirmation checks and booking checkpoint directly from `app/src/main`. Starting a JS refresh never calls the booking tool. The Play Store Uber app handles the actual account and transaction. [Expo development builds](https://docs.expo.dev/develop/development-builds/use-development-builds/)

**Reproduce on this Mac** using Node 22 or 24, the Android Studio JDK, Android SDK 36, NDK 28.2.13676358 and CMake 3.22.1. The example builds for a modern ARM64 phone. Choose its ABI when using a different emulator.

```sh
cd mobile
npm ci
npx expo prebuild --platform android --no-install
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
(cd android && ./gradlew :app:assembleDebug -PreactNativeArchitectures=arm64-v8a)
npm start -- --port 8081
```

While Metro runs, use a second terminal from the repository root. Use the Python environment in the test setup below or install `tools/requirements.txt` in a virtual environment. This command writes the project QR and waits for first-time pairing or a previously paired phone. Add `--device SERIAL` for an already authorised USB phone. Use `--qr-only` to regenerate just the Expo link or `--new-pair` to choose a different phone. If the first-use code expires after 30 minutes without a scan, rerun the command. The helper exits after installing and opening the client. Keep Metro running while editing.

```sh
/tmp/sanghi-install-venv/bin/python tools/expo_phone.py \
  --server "http://$(ipconfig getifaddr en0):8081"
```

**Expo ride tests.** The separate `rideQa` build has application ID `in.sanghi.mobile.qa`. Only this build uses the local voice-protocol test double and the Android ride fixture. Start Metro on port 8081. The harness restricts execution to a disposable emulator, resets its test data and sets up port forwarding. The APK distributed for the phone is built with `assembleDebug` and targets Google and `com.ubercab`.

```sh
(cd mobile/android && ./gradlew :app:assembleRideQa -PreactNativeArchitectures=arm64-v8a)
./gradlew :ride-fixture:assembleDebug
adb -s emulator-5572 install -r mobile/android/app/build/outputs/apk/rideQa/app-rideQa.apk
adb -s emulator-5572 install -r ride-fixture/build/outputs/apk/debug/ride-fixture-debug.apk
/tmp/sanghi-install-venv/bin/python tests/emulator_ride.py --serial emulator-5572 --expo
```

**Build delivered for this phone test.** `Sanghi-Expo-dev.apk` targets ARM64 Android 9+; Android’s first-time wireless pairing scanner requires Android 11+. The helper uses USB-authorised ADB for older compatible devices when passed a serial. The Wi-Fi setup QR authorises one Mac and a test phone. The Expo project QR only opens the installed client. If the Expo welcome sheet covers the home screen on first launch, dismiss it to reach **Talk to Sanghi**. To repeat the Fast Refresh check, change “Where to?” in `mobile/App.js`, save, verify the new heading on the phone, then undo and save. The voice service, booking rules and the secure key dialog are native code and require a development-client rebuild when edited.

### Standalone native build and automatic reinstallation

For the developer’s Android 11+ phone, open **Settings → Developer options → Wireless debugging → Pair device with QR code**. Put the Mac and phone on the same Wi-Fi. Scan the **Sanghi-live.png** image displayed on the Mac using that screen’s scanner. The QR pairs the phone to this Mac for app development and expires after 30 minutes if unused. Only scan it on a phone you own or manage for development. Android’s regular Camera app is for the separate download link.

The Mac installs and launches the debug build after pairing. While the watcher is running, saving a change to the Android application sources or build configuration triggers a Gradle build, an in-place installation and an app restart. Previously saved app data, including the local Gemini key, is retained on compatible updates. An update interrupts an active voice session, so finish a booking test before editing. A compilation error leaves the working version on the phone. Return both devices to the same network with Wireless debugging enabled to reconnect. Some guest Wi-Fi networks isolate devices or block discovery.

To restart the watcher on the Mac from the project folder, run `/tmp/sanghi-install-venv/bin/python tools/live_phone.py`. If that environment no longer exists, use a Python environment with `tools/requirements.txt` installed. The watcher reuses the paired phone’s identity. Use `--new-pair` to select a different phone. Stop it with Ctrl+C in the terminal where it runs. On the phone, **Wireless debugging → Paired devices → Forget** revokes this Mac’s debugging access. This workflow is for developer-owned test devices. A Play testing track is the distribution route for other testers. [Android wireless debugging](https://developer.android.com/studio/run/device) · [Android’s pairing QR format](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/dev/adb_wifi.md)

### One-time installation and app setup

1. For testing on the developer’s own phone, keep Play Protect enabled and run the `app` module’s `debug` variant from Android Studio on the authorised USB device. Select the physical phone in the target menu. The QR downloads a browser-sideloaded APK. On some phones, including in India, Play Protect blocks that route because Sanghi declares an accessibility service. If the phone displays “App blocked to protect your device,” close the installer. For a group of testers, distribute through a Play Console testing track once configured. [Android device testing](https://developer.android.com/studio/run/device) · [Google’s explanation of fraud protection](https://security.googleblog.com/2024/02/piloting-new-ways-to-protect-Android-users-from%20financial-fraud.html?hl=en)
2. Open **Sanghi → Settings → Gemini API key**, paste a Gemini Developer API key with Live API access, and tap **Save**. Get a personal key from [Google AI Studio](https://aistudio.google.com/app/apikey). This build takes the key on the phone. There is no secret to add to Gradle or the source tree.
3. Install and sign in to the official Uber rider app, set up payment, and allow Uber the location access it needs. Set Uber’s interface to English for this first screen adapter. The Android screen reader rules and the rider’s spoken language are independent.
4. On Sanghi’s home screen, tap **Talk to Sanghi**. Read the disclosure and enable **Sanghi ride assistance** under Android Accessibility. Return to Sanghi. Allow microphone access and tap Talk again if Android returned you to the home screen. Some Android versions add a restricted-settings step for sideloaded accessibility services. Review the app’s disclosure before enabling this powerful permission.
5. Try “Mujhe ek Uber chahiye.” When asked where, give a full landmark, street, branch or locality. Listen for the options, then identify one by number or its distinctive locality. Saying yes to the address selects the destination. Approving the later fare authorises a real chargeable ride.
6. To stop, say “stop,” use **End voice session** in Sanghi, or stop the foreground service from its notification when available. Stopping the assistant leaves an existing Uber ride alone. Manage an already requested ride in Uber.

The APK in `dist/Sanghi.apk` targets the real Uber package and Google over TLS. `dist/Sanghi-install.png` is its QR. The download server exposes only that APK. If the Mac sleeps or changes Wi-Fi address, use the restart steps below.

## A complete example

| Rider or app event | Expected behaviour |
|---|---|
| “Book me an Uber.” | Gemini asks for the missing destination in the rider’s language. |
| “Blue Peacock Library, Bengaluru.” | The app opens Uber, finds the destination input and writes the supplied address. This example is arbitrary. There is no hard-coded list of places. |
| Uber displays North Gate and South Gate | Sanghi takes up to four visible candidate rows from the current suggestions and sends their exact labels to Gemini. It asks which address is correct and preserves locality information. |
| “The second one.” | The controller checks the current field, re-reads the options and selects that exact row. If the results have changed or disappeared, nothing is selected. |
| Uber shows pickup, destination, vehicle and price | Sanghi reads back the trip. A requested vehicle must have an available matching row. Without a preference, it tries Uber Go and otherwise reviews the first recognised offer. |
| “Yes.” | A new spoken response, the current review token and a current positive affirmation are required. The controller checks the route, selected vehicle, amount, quote age and action button immediately before tapping. |
| Fare changes from ₹184 to ₹220 | Sanghi replaces the approval token, announces the new fare and waits again. The old approval cannot book. |
| Uber shows “Looking for a driver” | The assistant can report a request in progress. “Driver assigned” requires separate visible evidence. Ask for status again to refresh it. |

## Components and trust boundaries

| Component | Responsibility |
|---|---|
| [Home](app/src/main/java/in/sanghi/ride/Home.java) and [route illustration](app/src/main/java/in/sanghi/ride/RoutePrint.java) | Native Android UI with a paper background, ink-blue large text, a custom illustrated route ticket and a single primary action. Pankti’s palette and its OFL-licensed Instrument Serif informed the design. The app includes the font licence. |
| [Vault](app/src/main/java/in/sanghi/ride/Vault.java) | Encrypts the personal key using AES-GCM and a non-exportable Android Keystore key. “Remove key” clears the stored credential. App backup is disabled. |
| [Voice service](app/src/main/java/in/sanghi/ride/Voice.java) and [Live session](app/src/main/java/in/sanghi/ride/LiveSession.java) | A user-started microphone foreground service stays alive while Uber is in front. The WebSocket streams 16 kHz mono PCM to Gemini and plays 24 kHz replies. It negotiates native audio output, input/output transcription and five named tools. An end-of-session or connection failure invalidates approvals. |
| [Ride controller](app/src/main/java/in/sanghi/ride/RideFlow.java) | Owns the address list, selection, vehicle, price, user approval and irreversible-action checkpoint. Uses short-lived local tokens for destination and fare, handles duplicate tool calls, and reports uncertain outcomes explicitly. |
| [Android accessibility service](app/src/main/java/in/sanghi/ride/RideAccess.java) | Looks only at the intended foreground ride app. Uses labelled accessibility nodes and standard set-text/click actions. No screen recording, coordinate tapping or general-purpose “click whatever Gemini says” tool. |
| [Spoken approval](app/src/main/java/in/sanghi/ride/Approval.java) | Requires a simple affirmative input transcript for a booking. Accepts common Indian-language responses. For an unfamiliar phrase, it can ask for a fresh yes or two spoken digits. The controller accepts the digits only when the new transcript matches its challenge for the current quote. A clear refusal ends the conversation when Gemini calls the stop tool. |
| [Ride fixture](ride-fixture/src/main/java/in/sanghi/fixture/Fixture.java) and [emulator runner](tests/emulator_ride.py) | Separate test app and local Gemini protocol double for repeatable end-to-end Android tests. They never request a real driver. Neither is included in the installable Sanghi APK. |

## Voice and language design

The model is `gemini-3.1-flash-live-preview`. Instructions ask it to speak naturally in the user’s language, accept code-switching, keep proper names, and ask for missing information. Gemini converts speech into calls to a small, language-independent ride controller. No separate per-language booking implementation or translation of the Uber UI is needed. Google documents multilingual native audio and differences by model. Coverage of every Indian language, dialect, pronunciation and confirmation phrase requires separate validation. The emulator exercises protocol events, including Hindi text and PCM transport. It cannot measure recognition or pronunciation. [Gemini Live documentation](https://ai.google.dev/gemini-api/docs/live-guide) · [Model announcement](https://blog.google/innovation-and-ai/technology/developers-tools/build-with-gemini-3-1-flash-live/)

A personal-device key keeps setup simple for this prototype. A public deployment should exchange a backend-held credential for short-lived client tokens. The personal key is used only with Google. The model receives microphone audio and the ride labels required for conversation. Uber handles accounts, payments and trip PINs. The adapter avoids password fields. [Live API authentication](https://ai.google.dev/gemini-api/docs/ephemeral-tokens)

## Voice tool contract

| Function | Inputs | Result and rule |
|---|---|---|
| `search_destination` | `address: string`, optional `vehicle: string` | Writes free-form text into Uber. Waits for visible, stable results after the field changes. Returns a ticket and ordered `options[]`. Empty, unreadable and unchanged pre-search rows are not accepted as new matches. |
| `confirm_destination` | `ticket: string`, `number: integer` (one-based) | Requires a fresh rider turn and a current ticket. Verifies text, ordering and the exact selected row before clicking. Returns a new review containing pickup, destination, vehicle, price and a different ticket. |
| `book_ride` | `ticket: string` | Requires a fresh spoken approval after the review. Re-reads the actual nodes. A changed price returns a replacement review. Success reports only the observed provider state. |
| `ride_status` | None | Reads the current Uber screen if available. Otherwise returns Sanghi’s local state and last message. |
| `stop_task` | None | Cancels the current assistance sequence and pending approvals. It cannot cancel an existing trip. |

The model receives opaque identifiers and the supplied labels. It cannot supply an amount to charge, a package to open, coordinates to tap or a raw Android action. The controller deduplicates repeated function-call identifiers within the session. The first consequential tap has a durable checkpoint across sessions.

## State and failure behaviour

```text
Idle → Searching → Destinations → Selecting → Review
                    ↑                             |
                    |       fare changed → fresh Review
                    |                             |
                    └── new address        spoken approval
                                                  ↓
                                              Submitting
                                             /          \
                                  request observed    uncertain
```

- **Address results.** The controller waits for the edited field to match the request and the candidate list to settle. It reads only visible suggestions. The first build exposes up to four. If none is suitable, the rider can give a more precise query. Duplicated place names require branch-level evidence. The adapter uses view IDs, list structure and bounded labelled rows. Apps with different markup may require a new selector.
- **Product selection.** Currency is read from an actual visible Indian-rupee amount tied to a vehicle row. Ambiguous multi-price rows, missing pickups, hidden destinations and an unrecognised booking button stop the automation. Unreadable information is handed back to the rider.
- **Approval.** A destination decision and a purchase decision are different events. Fare tokens expire after 90 seconds. A new address, ended session, cancelled task or changed price invalidates an earlier token. A new user response is required after the spoken review.
- **Irreversible action.** Before a tap that might book, a synchronous local write records an unresolved submission. If Uber presents a distinct “Confirm pickup” step after “Choose,” Sanghi accepts that one continuation only when the same pickup, destination, product and fare are visible. It does not repeat the original tap.
- **Interruption and recovery.** If Uber is no longer the foreground app, the controller cannot act on another app. A voice-session loss clears volatile approvals. If submission already started, a restart retains the checkpoint and will not submit again. The app keeps its last status on the ride ticket. A rider can inspect Uber, then use **Settings → Review previous booking** to allow a new ride. Restarting before a purchase requires a fresh search/review. This version does not promise full automatic restoration of every unfinished screen.
- **Unknown result.** A timeout, payment challenge, unfamiliar Uber layout or missing confirmation cannot produce a success claim. The rider inspects Uber directly. A later status check can report a known trip screen.
- **Scope.** Signed-in consumer Uber on Android, visible INR offers and recognised English Uber controls. The assistant can speak a different language from Uber. The prototype does not automate payments, sign-in, OTP entry or cancellation. Google Play distribution has its own accessibility disclosure and review process. [Google Play accessibility policy](https://support.google.com/googleplay/android-developer/answer/10964491)

## Build and reproduce

Use JDK 17 or 21, Android SDK Platform 35, the Android build tools and the included Gradle wrapper. On this Mac the JDK is bundled with Android Studio.

```sh
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
export ANDROID_HOME="$HOME/Library/Android/sdk"
./gradlew :app:assembleDebug :app:assembleRelease :app:lintDebug
```

- The debug build uses the real Google and Uber targets and is locally signed automatically.
- The release build produces an unsigned APK under `app/build/outputs/apk/release/`. For this personal installation, the delivered release APK is signed with the development Mac’s Android debug certificate. The manifest has debugging disabled. A distribution release needs the team’s own long-lived signing configuration.
- The QA build uses application ID `in.sanghi.ride.qa`, targets only `in.sanghi.fixture` and connects only to the local test WebSocket through ADB reverse. No Google credential is needed for these tests. A placeholder is entered through the same Settings UI.
- The project includes no Uber API key, Rider API, paid geocoding service or membership lookup. Uber’s installed app looks up addresses and displays its current prices. A real ride incurs Uber’s usual fare. Gemini usage is billed according to the user’s account.

## Cost per rider

Uber handles the ride fare in the rider’s own account. Sanghi makes zero Uber API calls. For Gemini 3.1 Flash Live, Google lists a free tier and paid audio rates equivalent to $0.005 per minute of audio input and $0.018 per minute of audio output. Availability and quotas depend on the Google project. [Google’s published Gemini Live prices](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-live)

For budgeting, assume a ride conversation uses two minutes of billed audio input and one minute of audio output. That gives an illustrative **$0.028 of audio per attempt**, or **$0.28 for ten attempts per user per month**. Text inputs and outputs, turn history, retries and the actual billable usage can change the total. Android microphone frames from the test double do not provide billable Gemini usage. For a measured figure, capture the billing project’s usage for a batch of completed, declined and retried conversations, then divide the incremental cost by both attempts and successfully completed bookings.

## Verification record · 5 December 2026

| Check | Observed result |
|---|---|
| Android build and lint | Release and QA builds succeeded. Debug lint reported zero errors and eleven warnings. |
| Install link | Decoded the PNG. The Android emulator fetched 2,737,829 bytes from the LAN endpoint. The SHA-256 matched the release and the copy in Downloads. The downloaded release APK installed and cold-launched to the Talk screen. |
| Arbitrary destination and provider state | The QA app typed a supplied address into a second Android app, read its two suggestions and tapped the confirmed second branch. Observed a request in progress followed by driver assigned. Replaying the same tool call kept the booking counter at one. |
| Fare change | The displayed ₹184 changed to ₹220. The earlier approval produced zero requests. A new approval created one. |
| Changed destination results | The list changed before selection. The stale confirmation produced zero requests. |
| Decline | A negative reply followed by a deliberately incorrect model booking call produced zero requests. |
| Missing pickup | A quote without a readable pickup produced zero requests. |
| Unknown outcome | The first tap created one simulated request. An unrecognised result caused Sanghi to report uncertainty and block a retry. |
| Restart after uncertainty | Force-stopped Sanghi, relaunched it and started a new voice session. Request count remained one after another booking attempt. |
| Two-step provider flow | The fixture required both Choose and Confirm pickup. The reviewed route and price matched at both steps. One request was recorded. |
| Wrong foreground app | Navigated away from the ride screen before approval. Sanghi issued zero requests. |
| Spoken numerical fallback | After an unrecognised approval phrase, a fresh transcript containing the requested two digits in Bengali script unlocked exactly one simulated request. |
| Real Gemini connection with invalid credentials | The installed release reached Google’s Live endpoint from the emulator. An intentionally invalid key produced a key-specific Settings prompt. The service stopped and returned to the Talk screen, and the test credential was removed. This checks the real connection and authentication failure path. |
| Custom Expo development client | Verified that the installed development client opens the Expo project link. Changing and reverting the heading in App.js updated the running emulator screen with the same process ID and APK installation time. |
| Expo booking regression suite | Ten distinct Android fixture scenarios passed through the Expo screen and native bridge. The signed phone build uses the Uber package and Google endpoint. Its separate QA build uses controlled transcripts, PCM and fixture addresses. |
| Focus change before booking | Testing exposed a stale accessibility node after leaving the ride app. The adapter now verifies the focused, active application window and refreshes the node before acting. The regression test switched to the launcher before approval and recorded zero booking requests. |
| Real Gemini audio and real Uber | Pending. The only attached device was an Android 11 emulator without a signed-in Uber account. The run used synthetic transcripts, reply audio and model tool calls. Actual speech recognition, pronunciation, real Uber layout matching and driver dispatch still need verification on a handset. |

**Expo development APK SHA-256** `b1c9a74648b6d7fcffc69626ce2996a7c90ac9937a5107d21ae67222095fae2e`

**Standalone release SHA-256** `b056da6eb72996fe7cf5fe897694d3acd78742a6f50e95b08d5bce1e90245461`

## Repeat the Android end-to-end suite

Use Python 3.11 or later and a disposable Android emulator. The test deliberately clears the two QA packages and resets its accessibility service selection. The checker refuses a physical phone. Replace the serial with the emulator’s actual serial.

```sh
python3 -m venv /tmp/sanghi-test
/tmp/sanghi-test/bin/pip install -r tools/requirements.txt
./gradlew :app:assembleQa :ride-fixture:assembleDebug
adb -s emulator-5572 install -r -g app/build/outputs/apk/qa/app-qa.apk
adb -s emulator-5572 install -r ride-fixture/build/outputs/apk/debug/ride-fixture-debug.apk
/tmp/sanghi-test/bin/python tests/emulator_ride.py --serial emulator-5572
```

The test starts the app, saves a test credential through Settings, enables accessibility on the emulator and taps Talk. It verifies the Live setup and receives microphone PCM frames. It emits controlled model tool calls, synthetic transcripts and audio response frames, then asserts the actions performed in a separate real Android process. It checks the fixture's persisted booking counter, so a spoken claim alone cannot pass. The synthetic example address is generated by the fixture in response to the typed query. The production app has no knowledge of that address.

## Rebuild the phone APK

The QR always downloads the file currently at `dist/Sanghi.apk`. After a source change, build, sign and verify a new copy before replacing the served file. Use the same signing key to install updates over this build. These commands use the existing local development keystore and prompt for its password. Store production signing credentials separately.

```sh
./gradlew :app:assembleRelease :app:lintDebug
SANGHI_BUILD_TOOLS="$ANDROID_HOME/build-tools/35.0.0"
mkdir -p dist
"$SANGHI_BUILD_TOOLS/zipalign" -p -f 4 \
  app/build/outputs/apk/release/app-release-unsigned.apk dist/Sanghi-aligned.apk
"$SANGHI_BUILD_TOOLS/apksigner" sign --ks "$HOME/.android/debug.keystore" \
  --ks-key-alias androiddebugkey --out dist/Sanghi.next.apk dist/Sanghi-aligned.apk
"$SANGHI_BUILD_TOOLS/apksigner" verify --verbose dist/Sanghi.next.apk
mv dist/Sanghi.next.apk dist/Sanghi.apk
```

## Physical acceptance run

Use a signed-in test handset and a valid Gemini key. First ask for a real address with two plausible branches, choose the second and decline at fare approval. Verify the branch and zero new trips in Uber. Repeat in the person’s preferred language, including a correction and a plain refusal. For a paid dispatch test, use a route the rider genuinely intends to take. Read the actual fare and get their explicit spoken yes. Check request-in-progress or the driver assignment in Uber. Record phone model, Android/Uber version, Uber UI locale, spoken language, steps passed, and the first unrecognised control. Keep API keys, personal addresses and driver details out of shared test records.

## Regenerate the install QR

With the Mac and phone on the same Wi-Fi, run this from the project folder. Use the Wi-Fi interface’s actual address if it is not en0. The phone downloads the signed APK directly. A QR generated for a previous IP will need replacing.

```sh
/tmp/sanghi-test/bin/python tools/phone_download.py \
  --ip "$(ipconfig getifaddr en0)" --port 8767 \
  --apk dist/Sanghi.apk --qr dist/Sanghi-install.png
```

The server binds to the local Wi-Fi address and only serves `/Sanghi.apk`. It does not expose the repository, a directory listing, API keys or the test transport. The Mac must remain awake while the phone downloads. Scan with Android Camera, then tap the download and install prompts. If the devices are on separate networks, transfer the APK directly.
