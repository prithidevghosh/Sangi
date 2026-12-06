# Call protection on Android

An older adult receives a call from someone claiming to be from their bank. Sangi can check a carrier-provided caller-ID signal before ringing, and the person can tap **Check this call** during the conversation. The checklist works offline. The system dialer remains responsible for answering and ending calls.

## What Android actually supplies

The user chooses Sangi as the caller-ID and spam app on Android 10 or later. Android Telecom delivers eligible incoming telephone calls to the screening service and expects a decision within five seconds. Sangi immediately allows the call. It then saves a small local assessment and posts a notification when Android permits it. Eligible calls generally exclude contacts and private or restricted numbers. Carrier ID verification is available from Android 11 and depends on the network. WhatsApp and other app-to-app calls can use the manual checklist. [Android call-screening contract](https://developer.android.com/reference/android/telecom/CallScreeningService) · [Android caller-ID verification statuses](https://developer.android.com/reference/android/telecom/Connection#VERIFICATION_STATUS_FAILED)

The screening callback supplies call metadata. Access to both sides of cellular-call audio requires privileged system permissions. Sangi uses short, tappable reports about what the caller requested. The voice service pauses when it detects phone-call audio mode. On Android 13 or later, users can decline notification permission and still reach the checklist in Sangi. Device lock-screen and notification-channel settings determine warning visibility. [Android audio-input sharing](https://developer.android.com/media/platform/sharing-audio-input) · [Android notification permission](https://developer.android.com/develop/ui/compose/notifications/notification-permission)

## How evidence changes the warning

| Evidence | User-facing result |
| --- | --- |
| Carrier verification unavailable or passed | A quiet **Check this call** action on eligible calls. Caller intent remains unknown. |
| Carrier verification failed | A warning that the displayed number may be spoofed. |
| Person reports a request to reveal a bank or login OTP, PIN, or allow remote screen access | A high-risk warning gives the particular reason and asks the person to end the call and verify independently. |
| Person reports a threat of arrest or disconnection coupled with a demand for money | A high-risk warning explains the coercive request. |
| Person reports a payment request without further detail | Caution and an independent verification step. A routine bill reminder is possible. |
| Person reports suspected financial loss | Contact the bank through its official channel. In India, report financial cyberfraud promptly on 1930 or cybercrime.gov.in. |
| Ordinary OTP arrives, unknown number calls, or person is unsure | These facts alone cannot establish fraud. Sangi does not label a caller a criminal. |

RBI describes vishing, credential collection and remote-access scams. TRAI advises checking disconnection threats through the operator. The Ministry of Home Affairs describes impersonation and coercive demands for money during so-called digital arrests. [RBI consumer advisory](https://www.rbi.org.in/scripts/FS_PressRelease.aspx?prid=53185) · [TRAI advisory and reporting routes](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2047369&lang=2&reg=48) · [MHA advisory](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2020570&lang=2&reg=48)

## State and safeguards

Sangi checks for an active call immediately before requesting a ride and before confirming Uber’s final pickup. A new warning after either question invalidates that answer and requires fresh approval. Old checklist entries, including entries saved by older app versions, remain available for advice when starting a later ride. The person can mark a saved warning as checked after hanging up.

The optional trusted callback number is entered separately while off-call. Sangi opens a dialer preview for the person to review. It never populates that field from a caller or shared message. RBI recommends obtaining contact numbers from an official source. [RBI guidance on independent contact details](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=57244)

Sangi stores a carrier-verification category, the user’s selected category, times and the open-warning state in private app preferences. The optional locally saved callback number is separate. The recent-call voice tool receives the structured result. It cannot read a caller’s number, call recording, SMS body, OTP digits or call log through this feature.

## Acceptance

Run the Android QA unit tests for unknown or verified caller IDs, failed verification, ordinary OTP delivery, OTP requests, remote access, threat-linked payments and financial loss. Run the following command on a disposable telephone-capable emulator with the QA APK installed.

```sh
python tests/emulator_call.py --serial emulator-5554
```

The test uses the Android Emulator's simulated GSM modem. It checks that Telecom delivered an incoming call, the call kept ringing, a checklist notification was posted, and a manually reported OTP request held paid actions until hang-up and clearance. It never originates a real call. OEM lock-screen presentation, carrier verification availability, local-language comprehension and real-world classification accuracy require handset and user testing.
