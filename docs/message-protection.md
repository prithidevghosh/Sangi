# Checking a suspicious message

In a messaging app that offers Android text sharing, select the message, tap **Share**, then **Check message with Sangi**. Sangi immediately shows its strongest warning sign and one next step. Tap **Hear this advice** to hear those fixed explanations through an installed offline English voice. TalkBack users can swipe between the result, reason and next step. If the wording is unfamiliar, tap **Choose what they asked for**. You can also tell Sangi “Someone asked me to read out my login code. Is this suspicious?” Keep the code itself private.

## Which warning signs matter?

| What the user describes or shares | What Sangi shows |
| --- | --- |
| A routine login code arrives | An inconclusive result and a reminder to keep the code private. |
| A person asks for the code, screen control, a fee to release a prize, or a UPI PIN to receive money | A strong warning and the action that raised it. |
| A message threatens a service cutoff and includes a link or a callback request | Likely phishing. Open the provider’s own app or independently verify the contact. |
| A link or an urgent request for money, with little context | Caution. More context is needed. |
| Promotional language alone | A possible promotion. The user knows whether they subscribed. |
| A user explicitly reports they have already lost money | Contact the bank through its official channel and report promptly to India’s 1930 helpline or cybercrime.gov.in. |

RBI describes frauds that combine KYC pressure, threatened account closure and requests for credentials or app installation. Its banking guidance separately describes scammers misusing UPI collection requests and remote-access tools. These documented behaviours are the basis for Sangi’s warnings. The service does not authenticate a sender or estimate the probability of fraud. [RBI on KYC fraud](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=57244) · [RBI on digital payment fraud](https://www.rbi.org.in/scripts/FS_PressRelease.aspx?prid=53185)

The Department of Telecommunications directs people receiving suspected fraudulent SMS or WhatsApp messages to Chakshu. It directs people who have already suffered financial fraud to 1930 or the National Cyber Crime Reporting Portal. Sangi displays advice and leaves reporting to the user. [DoT’s reporting guidance](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2240592&lang=2&reg=3)

## Privacy and language coverage

Android delivers only the selected plain text through its Sharesheet. The check runs offline, normalises Unicode forms and removes invisible formatting characters. The message body is discarded. The result screen uses fixed explanations and never prints the private message, plays a code, opens a link or rings a number supplied by the sender. No SMS permissions or notification access are needed. These choices follow Android’s documented sharing mechanism and Google Play’s restrictions on broad SMS permissions. [Android sharing documentation](https://developer.android.com/develop/ui/compose/sharing/receive) · [Google Play SMS permissions policy](https://support.google.com/googleplay/android-developer/answer/10208820)

Keyword recognition is strongest in English and covers common Hindi, Hinglish and Bengali requests plus selected code-sharing terms in other Indian scripts. Screenshots and attachments are outside this text check. Ambiguous text stays inconclusive. The user can add an observed behaviour manually, including when the wording or script is unfamiliar. The shared-message card is in English; a spoken description can be discussed in the language supported by the active Gemini session. Speech a person chooses to dictate is processed by that live voice service.

## API and verification

The authenticated endpoint `POST /v1/safety/message-check` and Gemini tool `assess_message` accept the same `signals` array. For example, `{"signals":["otp_notice","requests_secret"]}` returns `level: high_risk`, `signal: requests_secret`, `sender_verified: false`, a fixed reason and a protective next step. An empty array returns an inconclusive result. The shared-message activity reads the identical decision table from the APK. The endpoint has no message-body field or database writes.

The backend regression suite exercises precedence, benign codes, unknown input, authentication and the shared Android/backend policy. The Android check sends actual plain-text share intents to the installed QA app, reads the result through Android’s UI automation framework, and checks for accidental disclosure of the input. Run `python tests/emulator_message_safety.py --serial emulator-5554` with an installed QA APK on a disposable emulator.
