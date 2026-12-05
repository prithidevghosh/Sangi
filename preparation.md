# Sanghi · Uber by voice on Android

## Goal and scope

A rider speaks an arbitrary address, hears the address matches actually visible in Uber, chooses a branch and reviews the pickup, destination, vehicle and fare. A second spoken decision authorises the specific quote. The current adapter targets the signed-in Uber Android app, English control labels and Indian rupees. Spoken language is independent of the Uber interface language. Recognition across every Indian language and dialect has not been established.

The [README](README.md) contains the first-run instructions, Android prerequisites and Expo QR workflow. Configure the server before building a phone client. Only the backend reads the root `.env`. Neither the settings screen nor the public Git history contains the Gemini key. The custom Expo client includes the native voice and accessibility services. Standalone Android and Expo builds use the same device executor.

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

## Who owns each decision

| Component | Responsibility |
|---|---|
| [HTTP and stream gateway](backend/api.py) | Authenticates devices, creates single-use stream leases, limits session starts, exposes checkpoint reconciliation and terminates sessions. |
| [Voice session](backend/voice.py) | Connects to Google using the server credential, supplies the [model setup and tool schemas](backend/gemini_setup.json), streams audio, assembles transcriptions and routes tool results. |
| [Ride policy](backend/rides.py) | Owns the destination list, selected option, vehicle preference, quote, speech approval, quote expiration and transition rules. A correction, changed fare or unclear reply requires renewed review. |
| [Booking store](backend/store.py) | Uses a SQLite primary key per provisioned device. A booking operation is committed before a submit command leaves the backend. An unknown outcome keeps the interlock across server and phone restarts. |
| [Android transport](app/src/main/java/in/sanghi/ride/Backend.java) and [audio service](app/src/main/java/in/sanghi/ride/LiveSession.java) | Establish HTTPS and a secure WebSocket to Sanghi, capture microphone PCM, play response PCM and route narrowly defined device commands. A session interrupted by a call stops assistance. |
| [Android executor](app/src/main/java/in/sanghi/ride/RideFlow.java) and [accessibility adapter](app/src/main/java/in/sanghi/ride/RideAccess.java) | Read actual visible labels, apply the chosen option, read the quote and check it again before a tap. The phone keeps its own durable checkpoint before the first consequential tap. |
| [Expo screen](mobile/App.js) and [native bridge](mobile/modules/sanghi-ride/android/src/main/java/in/sanghi/ride/SanghiRideModule.kt) | Display the current ticket, start or stop assistance and open accessibility settings. Saving a UI edit can refresh the screen while Metro runs. |

## HTTP API

Base URL for local device testing is `https://<Mac-IP>:8791`. The API’s OpenAPI document is at `/openapi.json` and its interactive description is at `/docs`. Device endpoints expect `Authorization: Bearer <device credential>`. The development provisioning script creates an independent credential scoped to this local backend. It cannot call Gemini directly. A client built before provisioning has to be rebuilt.

| Method and path | Contract |
|---|---|
| `GET /healthz` | Process liveness. Returns 200 even when voice has not been configured. |
| `GET /readyz` | Returns 200 if a provider credential is configured, or 503 if missing. This checks configuration presence, not validity or remaining quota. |
| `POST /v1/voice/sessions` | Returns 201 with `id`, `stream_token`, `expires_in`. Each lease can open one stream within 30 seconds. Returns 401 for bad device authentication, 503 for missing provider configuration, 409 for an existing lease/session and 429 after the per-device start allowance is exhausted. |
| `WS /v1/voice/sessions/{id}/stream` | Requires `Authorization: Bearer <stream_token>`. Upgrading consumes the token. Either endpoint closing ends the upstream model session. The server bounds streaming time to 15 minutes. |
| `DELETE /v1/voice/sessions/{id}` | Cancels the owner’s lease or active session; returns 204. This does not cancel an existing Uber trip. |
| `GET /v1/ride` | Returns `{"pending_operation":null}` or the device’s opaque unresolved operation ID. |
| `POST /v1/ride/reconcile` | Requires `{"checked_uber":true,"operation":"<observed id>"}` with no active voice session. A changed operation is rejected with 409. The phone’s Settings action asks the person to check Uber before clearing both checkpoints. |

### Streaming contract

| Direction | Messages |
|---|---|
| Phone → Sanghi | `{"type":"audio","data":"<base64 PCM>"}` carries mono signed 16-bit, 16 kHz audio. `{"type":"result","id":"<command id>","result":{...}}` completes exactly the specified outstanding command. |
| Sanghi → phone | `ready` starts capture; `audio` contains base64 24 kHz PCM; `activity` refreshes the voice-session timeout; `interrupt` flushes playback; `cancel` pauses the current device operation. |
| Sanghi → phone | `{"type":"command","id":"<uuid>","action":"quote","args":{"vehicle":"Uber Go","destination":"<confirmed label>"}}`. Allowed actions are `search`, `select`, `quote`, `submit`, `status` and `stop`. The protocol exposes no arbitrary Android package launch, coordinates or general-purpose tap. |

The public phone API accepts audio and command receipts. Gemini’s credentials, system instruction and tool declarations stay upstream of that boundary. The server serialises consequential tool calls, recognises replayed call IDs within a session, and limits receipt waits. Returned screen labels are data, including when a label resembles an instruction.

## State, approval and recovery

1. **Search.** A fresh rider utterance supplies a free-form address. Android opens Uber, enters the string, waits for the field and suggestions to settle, and returns up to four visible labels. The backend issues an opaque ticket tied to that list.
2. **Select.** The model speaks the options and waits for a rider turn. The server resolves a valid one-based choice. The device verifies the complete list, in order, and the original search field before tapping the exact label. A changed list causes a fresh search.
3. **Choose a vehicle.** Android reads the visible ride types. The server honours the requested type or defaults to Uber Go when available, then to the first recognised offer. A missing requested product is reported. Android verifies the product selection and returns its visible fare and route.
4. **Review.** The server requires the observed destination and vehicle to match its selection, a readable pickup and a rupee-denominated fare. It creates a new 90-second quote ticket. Gemini is instructed to read all four details and wait. An affirmative answer to the address choice cannot approve this quote.
5. **Approve.** The backend gates a booking tool call on a fresh transcript after the model’s spoken prompt. It recognises a set of simple affirmative phrases. For an unclear reply it can ask for a one-time two-digit spoken response tied to the quote. Known explicit refusals invalidate the ticket. Speech is not biometric proof of identity.
6. **Submit.** The server reserves the operation in SQLite. The device rechecks the focused Uber window, pickup, destination, selected vehicle and fare. A pre-tap fare change clears that reservation and requires a new server ticket. A separate “Confirm pickup” step is allowed only for the same visible reviewed trip. A repeated model call cannot silently trigger another ride.
7. **Observe.** A result requires visible Uber request or driver-assignment evidence. A transport failure, process stop or changed screen after dispatch leaves the operation uncertain. Sanghi does not retry the booking tap. End the session, inspect the Uber trip and use **Settings → Review previous booking** before starting another request.

## Running the integration suite

Use Python 3.11+, the dependencies in `backend/requirements-test.txt` and `tools/requirements.txt`, and a disposable Android emulator. The harness resets the test packages and their accessibility-service selection. It refuses physical devices. The QA build targets the ride fixture and loopback API. The phone build targets the local TLS backend and the real Uber package. Start Metro on port 8081 for Expo tests.

```sh
.venv/bin/pip install -r backend/requirements-test.txt -r tools/requirements.txt
.venv/bin/python -m unittest discover -s tests/backend
./gradlew :app:assembleQa :ride-fixture:assembleDebug :app:lintDebug
(cd mobile/android && ./gradlew :app:assembleRideQa -PreactNativeArchitectures=arm64-v8a)
adb -s emulator-5572 install -r ride-fixture/build/outputs/apk/debug/ride-fixture-debug.apk
adb -s emulator-5572 install -r app/build/outputs/apk/qa/app-qa.apk
adb -s emulator-5572 install -r mobile/android/app/build/outputs/apk/rideQa/app-rideQa.apk
.venv/bin/python tests/emulator_ride.py --serial emulator-5572 --expo
```

The harness starts an actual FastAPI server on port 8790 with a disposable SQLite database. A Gemini protocol fixture on port 8786 receives the server’s setup and microphone frames, then produces timed model events. A separate Android fixture renders searchable places and rides, updates prices and independently counts request taps. The backend and the UI communicate over the same session API as the handset build. Run the last command without `--expo` to exercise the standalone Android entry point.

## Verification record

| Check | Observed result |
|---|---|
| API and policy unit suite | Six tests passed, covering device authentication, missing provider configuration, conflicting sessions, token scope and replay, refusal, expired approval, mismatched quotes and durable reservation after a lost receipt. |
| Android integration | Ten Expo emulator scenarios passed against the FastAPI backend, local Gemini protocol peer and Android ride fixture. The standalone Android entry point also passed booking, changed fare, uncertain result and restart recovery. |
| Shipped developer client and HTTPS | A clean install showed **Ready when you are**, opened Settings without a key prompt, and reached the provisioned backend over TLS. With the server key empty, Talk correctly surfaced the backend’s HTTP 503 configuration state. |
| Live acceptance | No provider key was configured during verification. The emulator lacked a signed-in Uber account. Live speech and paid dispatch are still unverified. |

## Remaining physical device test

Emulator coverage includes selecting the second branch, a premature booking call, a changed price, replaced search results, a missing pickup, an explicit refusal, an unrecognised result, process restart, a two-step pickup, foreground loss and numeric confirmation in Bengali script. A duplicate call returns the previous result. Tests inspect the fixture’s request count. They do not measure live speech recognition, natural-language accuracy or dispatch through a real rider account.

For physical acceptance, add the developer key to the backend’s local environment, use a signed-in Uber phone and choose an actual address with multiple branches. Confirm the branch and decline the first quote. Check Uber’s trip activity. For a real dispatch, use a ride the rider intends to take, approve the actual fare and verify Uber’s request or driver screen. Record OS, Uber version, spoken language, selected branch and pass/fail; omit addresses, recordings, credentials and driver details from shared evidence.

## Operating limits

The local setup provisions a certificate tied to the Mac’s IP and one device identity. If the IP changes, rerun `tools/configure_backend.py`, restart the server and rebuild the client. Local credentials, TLS private keys, SQLite state and generated packages stay out of Git. SQLite stores the unresolved operation ID and device identity. Destination labels and transcripts are transient session data; audio and ride labels are sent to Google for inference.

The backend runs one worker. Multiple public workers would need shared lease storage and coordination. For a public rollout, issue revocable credentials per rider/device and use managed HTTPS, quotas and operational monitoring. A publicly readable source repository does not provide a hosted voice service.

## Cost per rider

Uber handles the ride fare in the rider’s own account. Sanghi makes zero Uber API calls. For Gemini 3.1 Flash Live, Google lists a free tier and paid audio rates equivalent to $0.005 per minute of audio input and $0.018 per minute of audio output. Availability and quotas depend on the Google project. [Google’s published Gemini Live prices](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.8-live)

For budgeting, assume a ride conversation uses two minutes of billed audio input and one minute of audio output. That gives an illustrative **$0.028 of audio per attempt**, or **$0.28 for ten attempts per user per month**. Text inputs and outputs, turn history, retries and the actual billable usage can change the total. Android microphone frames from the test double do not provide billable Gemini usage. For a measured figure, capture the billing project’s usage for a batch of completed, declined and retried conversations, then divide the incremental cost by both attempts and successfully completed bookings.

