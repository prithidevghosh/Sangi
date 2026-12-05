# Sangi — judges’ feedback and 72-hour build plan

## Feedback received

> Empathetic, well-scoped companion for elderly users with smart post-interruption state recovery. Deepen the prototype by specifying explicit API schemas and state-machine logic, adding concrete scam-detection guardrails during suspicious calls, and detailing per-user unit economics.

## Feature scope

Target one physical Android phone. Start Gemini Live in multilingual mode. Reply in the language the person uses, allow a spoken language override and reuse the same action logic across languages. Android performs a small set of named actions and verifies their results. These are planned features. The acceptance checks below define what the team can claim after the build.

| Capability | What we will demonstrate |
|---|---|
| Everyday phone help | Open a supported app, call a saved contact through the dialer, draft a WhatsApp message for review, play or pause a bhajan on YouTube, adjust media volume, and open Maps directions to a saved place. Ask which person the user meant when names overlap. The user makes the final call or send tap. |
| Switch who does the next step | On the YouTube flow, “show me” highlights a choice, “I’ll try” waits while the person taps, and “you do it” continues from the resulting screen. Reuse the same task record across all three. |
| Pick up after an interruption | Pause on a call, app switch outside the expected flow or loss of the voice session. Save the last verified step locally. On return, read the screen, tell the person what remains and ask whether to continue. If the previous action’s result is uncertain, stop for review. |
| Explain an approval | Open Uber with a destination and read back the pickup, destination, ride type and fare when visible. Accept corrections by voice. Bind approval to those details and ask again if they change. For the 72-hour build, open the signed-in Uber app using a destination deep link. With the rider’s accessibility permission, use a fixed sequence to select the requested product, read the route and fare, and ask for a spoken yes. Re-read the terms immediately before the first button that can request the ride. Tap it once only when those terms match. Check the next screen for a request in progress. If the result is unclear, hand control back and avoid a second tap. Demonstrate the irreversible step on a labelled simulator if the team wants a zero-fare demo. If the fare is unavailable, hand control back. |
| Help during a suspicious call | Give the user a large “Check this call” action. While the call is active, use tappable choices such as “They asked for a code” and an optional user-selected message. Show the reason immediately. After the call, offer spoken explanation and a callback to a separately verified number saved during setup. |

**What improves on Maga.** Maga already has guided taps, automatic actions, fare confirmation, media controls and scam-text warnings. Sangi’s proposed improvement is continuity and control across those features. The same task survives a handoff, an interruption and a changed fare. The scam check combines what the caller requested with what the user chose to share. The comparison is grounded in the [Maga feature review](./reference.md).

## Language coverage and hands-free rides

Google describes Gemini 3.1 Flash Live as supporting 90+ languages globally. The Gemini Developer API language table includes Assamese, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi, Nepali, Odia, Punjabi, Sindhi, Tamil, Telugu and Urdu, plus Indian English. Google Cloud also publishes a model-specific language table. Record the model ID and endpoint used for each test. Universal Indian-language coverage remains a product goal. [3.1 model announcement](https://blog.google/innovation-and-ai/technology/developers-tools/build-with-gemini-3-1-flash-live/) · [Developer API language table](https://ai.google.dev/gemini-api/docs/live-guide#supported-languages) · [Cloud language table](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api/configure-language-voice)

Keep the user's original place names and resolve them to map locations or saved aliases. For each language we call tested, have a speaker verify a new destination, a correction, a refusal and a fare change on the phone. For gaps, evaluate BHASHINI recognition, translation and speech output by language pair. Route translated requests to the same Gemini task tools. Offer this as a separate speech path only after testing both directions. [BHASHINI pipeline discovery](https://bhashini-developer-portal.bhashini.co.in/docs/api/overview)

The optional server API path is eligible only if Uber confirms approval and zero API-access fees for Sangi. The public Riders introduction requires approval and gives no price for our integration. In the default handset path, the rider uses the installed Uber app and its saved payment method. Real trips still incur the rider’s fare. [Uber access policy](https://developer.uber.com/docs/riders/introduction) · [Google Play accessibility automation policy](https://support.google.com/googleplay/android-developer/answer/10964491)

For the optional API path, link the Uber rider account once, request location permission and use an available payment method. A vague ride request prompts for a destination. Resolve any ambiguous pickup or branch, quote the ride, and speak the exact details. A spoken yes authorises that quote. An explicit one-turn request with a known route, vehicle and maximum fare can authorise booking within those bounds. After submission, persist the provider request ID and distinguish searching for a driver from driver assigned. After an uncertain submission, reconcile the current trip before considering a retry. Public booking depends on Uber granting the app the relevant access. [Uber booking scope and endpoints](https://developer.uber.com/docs/riders/guides/migration-steps) · [Uber integration options](https://developer.uber.com/docs/riders/ride-requests/introduction)

## API contracts

Use these typed messages between the voice layer and the Android task controller. The controller owns state, verifies the screen and runs the checks locally. Gemini proposes an intent or explains a result.

```ts
type Goal = "open_app" | "call_contact" | "draft_message" | "play_video"
  | "media_control" | "directions" | "ride_review" | "book_ride";
type State = "active" | "waiting_user" | "paused" | "review" | "done" | "cancelled";
type Task = { id: string; goal: Goal; state: State; version: number; step: string };
type Start = { goal: Goal; mode: "guide" | "assist"; target: string; draft?: string };
type Event = { taskId: string; expectedVersion: number; eventId: string } & (
  | { type: "interrupt" | "resume" | "cancel" | "user_took_over" | "assist_requested" }
  | { type: "screen_observed"; screenRef: string }
  | { type: "approve"; reviewId: string });
type RideReview = { reviewId: string; pickup: string; destination: string;
  vehicle: string; fareMinor: number; currency: "INR"; expiresAt: string };
type RideStatus = "needs_destination" | "quoted" | "submitting" | "searching_driver"
  | "driver_assigned" | "unavailable" | "needs_review";
type RideResult = { status: RideStatus; providerRequestId?: string; driverEtaMin?: number };
type RiskCheck = { callActive: boolean; requested: "share_code" | "pay"
  | "install_remote_app" | "none" | "unsure"; selectedMessageHasOtp: boolean };
type RiskResult = { level: "high" | "caution" | "no_signal"; reason: string;
  next: "end_call_then_callback" | "ask_what_was_requested" | "dismiss" };
```

`POST /tasks` accepts `Start` and returns `Task`. `POST /tasks/{id}/events` accepts `Event` and returns the updated task plus an optional `RideReview`. A repeated event ID returns the stored result. A stale version or expired review returns a conflict and the current task. `POST /risk/check` accepts `RiskCheck` and returns `RiskResult`. Its input contains no OTP digits, message body or caller audio.

## State transitions and safeguards

| Event | Controller behaviour |
|---|---|
| Start, manual tap or handoff | Begin in `active`. Enter `waiting_user` for a guided tap. Advance only when the expected screen change is observed. |
| Interruption | Move any unfinished task to `paused`, stop issuing actions and invalidate pending approval. Persist the task ID, expected screen and last verified step. |
| Return | Re-read the screen and reconcile it with the checkpoint. If the action already succeeded, record completion. If safe to continue, offer the next step. An ambiguous result stays in `review` for the user. |
| Approval or changed terms | Read the current quote again. Accept approval only for the matching, unexpired review. A change creates a new review. Missing essential details require manual review. |
| Cancel or finish | Cancel immediately from any unfinished state. A cancelled or completed task rejects further actions. Persist event IDs so a reconnect cannot repeat a side effect. |

**Call safeguards.** An OTP arriving alone gives no evidence that a caller is fraudulent. A user reporting a request to share a login code or install remote-access software triggers a high-risk warning even if the caller appears familiar. A vague payment request prompts clarification. “No signal” cannot certify the caller’s identity. While risk is unresolved, suspend Sangi’s message and payment-related actions. During the call, keep the Sangi microphone closed and the warning usable by touch. Offer a callback after hang-up using the independently saved number. Android restricts access to cellular call audio. [Android audio-input rules](https://developer.android.com/media/platform/sharing-audio-input)

## Unit economics

Use a paid-tier baseline so the figures remain meaningful after hackathon credits. For Gemini 3.1 Flash Live Preview, Google lists approximately **$0.005 per input audio minute** and **$0.018 per output audio minute**. For one active user sending two minutes of speech and receiving one minute of replies per day, fresh audio alone is about **$0.028/day or $0.84 per 30 active days**. This is a planning baseline. Session context, text, tool turns, retries and infrastructure can increase the bill. [Google Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)

For the judging demo, capture the selected model ID, billable input and output tokens by modality, completed tasks and session duration for each test user. Price the reported usage at that model’s rates, count retries, then add monthly backend cost divided by monthly active users. Show **cost per completed task** and **monthly cost per active user** beside the audio-only estimate. Use one short Live session per task and close it while paused.

## Build and test order

| Hours | Deliverable and acceptance check |
|---|---|
| 0–24 | Connect Gemini Live, implement the task record, and exercise the everyday actions on the chosen handset. Check the resulting app screen for a Hinglish request and at least two other Indian languages spoken by available testers. Record exactly which languages pass. |
| 24–48 | Finish YouTube handoff, ride review and recovery. Interrupt during selection, immediately after a tap, and at fare approval. Demonstrate zero duplicate actions and a fresh approval after the price changes. |
| 48–72 | Finish the call-safety card and usage meter. Test a routine OTP, a caller asking for the OTP, a remote-access request and an ambiguous payment request. Rehearse one continuous demo from ride review through the call and back to a refreshed fare. |
