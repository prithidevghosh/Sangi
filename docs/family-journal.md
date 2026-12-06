# Family journal

The pilot serves the dashboard at `/family/`. Signed-out visitors land on the sign-in page. Sign in checks for an existing family profile before requesting a code. An unregistered number carries over to Sign up, where submitting the registration form starts verification. Both flows verify ownership of the mobile number before displaying household data. A phone-verified account starts with an empty journal. Members stay pending until the elder opens **Settings → Family sharing** in an activated Sangi app, scans or types the code, reviews the requester’s name and accepts. **Stop sharing** on that phone disconnects it. Previously shared entries remain in the journal.

The Android app queues the category and time of each supported Sangi action. The journal shows voice sessions, checking Uber fares, using YouTube, checking a shared message and screening an incoming call. It refreshes every ten seconds and groups entries by the viewer’s local calendar day. Delayed events retain their original timestamp. Device pairing codes are one-use. Installation credentials, message text, contacts, destinations and audio are excluded from journal entries.

## Hosted configuration

Use the Sangi pilot’s Firebase project. Enable phone sign-in, configure the supported SMS regions, register the website origin as an authorized domain, and set the Cloud Run environment variable `SANGI_FIREBASE_WEB_API_KEY` to the Firebase web app’s public API key. Grant the family runtime service account the Identity Platform permission `firebaseauth.users.get` for the registration lookup. The API verifies Firebase ID tokens and reads its Firestore collections using the pilot service account. Keep direct client access to `sangi_families`, `sangi_family_invites` and `sangi_family_devices` denied in Firestore Security Rules. Build the pilot image from the backend directory to bundle the website. For a separately hosted family service, set `SANGI_FAMILY_ORIGIN` to its HTTPS Cloud Run origin when building the native app. Voice and ride requests continue to use the pilot origin. Roll out the native build at the agreed device handoff.

## Local preview

The family site runs with `uvicorn backend.family_site:app` and the same Firestore project as the pilot. For local development, run the API on port 18792 and Vite on port 4186. For isolated automated tests, start the Firebase Auth and Firestore emulators with project ID `demo-sangi` and the ports in `tests/family-firebase.json`:

```sh
firebase emulators:start --config tests/family-firebase.json --project demo-sangi --only auth,firestore
```

In another terminal at the repository root, using the pilot Python dependencies:

```sh
PYTHONPATH=.:tests python -m uvicorn family_preview:app --host 127.0.0.1 --port 18791 --timeout-keep-alive 90
```

Run `SANGI_FAMILY_API=http://127.0.0.1:18791 VITE_FAMILY_TEST_AUTH=1 npm run dev -- --port 4187` in the dashboard directory and run `npx playwright test`. The test runner retrieves verification codes from the Auth emulator. The website never displays a verification code. For Android QA, install the QA build on a disposable emulator and reverse its port 8790 to host port 18791. Use the browser’s pairing code in the app’s family settings. The QA server uses a fixed emulator-only installation identity.
