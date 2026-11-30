# UniPact on Google Play and the App Store

One app, **UniPact** (`my.unipact.app`), for every role. It is the same React code as the website, wrapped with
[Capacitor](https://capacitorjs.com) 8, in `unipact-frontend/android` and `unipact-frontend/ios`.

> The app ID `my.unipact.app` is permanent once the first build is uploaded to either store. Change it in
> `unipact-frontend/capacitor.config.json` (and re-create the platforms) **before** the first upload if you want
> another.

## What is different in the app

| | Website | App |
|---|---|---|
| Sign-in | HttpOnly cookies | Tokens kept in app storage, sent as `Authorization: Bearer` (header `X-UniPact-Client: native`; see `unipact_backend/native_app.py`) |
| Opening `/` | Landing page | Sign-in (signed-in people go to their home) |
| Check-in | Phone camera app opens the QR link | Also a **Scan to check in** button on Campus home (in-app scanner) |
| PDFs, CSV | Open in a new tab / download | Saved and opened with the phone's share sheet (open in a PDF viewer, save to Files, send) |
| Push notifications | — | Approvals waiting, decisions, join requests, report reminders, GHOCS claims (when Firebase is set up) |
| Delete account | Settings → Delete account | Same (Apple requires it in the app) |
| Service worker, "Add to home screen" card | Yes | Not used |

Payments: project fees are for work done by students outside the app, so they may be paid by FPX rather than
Apple/Google in-app purchase (App Store guideline 3.1.3(e), "goods and services outside of the app"). In the app,
FPX checkout opens in the browser. There are no digital subscriptions or upgrades in the app.

## Accounts (owner)

Registered as an individual for now (UniPact is an enterprise, not a Sdn Bhd); your legal name shows as the
seller, the app is still called UniPact. Move to an organisation account once UniPact is a Sdn Bhd.

- **Google Play Console**, personal account, USD 25 once. New personal accounts must run a **closed test with at
  least 12 testers for 14 days** before going public: use the pilot students and staff.
- **Apple Developer Program**, individual, USD 99 a year. iPhone builds need a Mac with Xcode (or a cloud build
  service).

## Build

```bash
cd unipact-frontend
npm ci
npm run build:app      # production build with .env.app (API https://api.unipact.my/api) + cap sync
```

- **Android:** open `android/` in Android Studio, or `cd android && ./gradlew bundleRelease` (needs the Android
  SDK). Upload the `.aab` to Play Console. Sign with Play App Signing; keep the upload key safe and out of git.
- **iPhone:** on a Mac, `npx cap open ios`, set your Team under *Signing & Capabilities*, add the *Push
  Notifications* capability, then *Product → Archive* and upload to App Store Connect / TestFlight.

Version numbers: Android `versionCode`/`versionName` in `android/app/build.gradle`; iPhone in Xcode (*General*).
Raise them for every upload.

Icons and splash screens come from `unipact-frontend/assets/` (`npx @capacitor/assets generate` re-creates them).

## Backend settings (Render)

| Variable | Value |
|---|---|
| `NATIVE_APP_ORIGINS` | Default `https://app.unipact.my,capacitor://app.unipact.my` (the app's pages). Leave as is unless `server.hostname` in `capacitor.config.json` changes. |
| `FCM_SERVICE_ACCOUNT_JSON` | Firebase service account key (JSON or base64). Push is off until it is set. |

## Push notifications (Firebase, free)

1. Create a Firebase project; add an **Android app** with package `my.unipact.app` and download
   `google-services.json` into `unipact-frontend/android/app/`.
2. Add an **iOS app** with bundle ID `my.unipact.app`; download `GoogleService-Info.plist` into
   `ios/App/App/` (add it to the Xcode target). In Apple Developer, create an **APNs key** and upload it in
   Firebase → Project settings → Cloud Messaging.
3. Firebase → Project settings → Service accounts → *Generate new private key*; put the JSON in
   `FCM_SERVICE_ACCOUNT_JSON` on Render.
4. Build the app with `VITE_PUSH_ENABLED=true` in `.env.app`. (Leave it off until step 1 is done: on Android, asking
   for push without `google-services.json` crashes the app.)

## Links that open the app

Email buttons link to `https://app.unipact.my/...`. To open them in the app instead of the browser:

- **Android:** serve `https://app.unipact.my/.well-known/assetlinks.json` with the app's SHA-256 signing
  fingerprint (Play Console → *App integrity*). The intent filter is already in `AndroidManifest.xml`.
- **iPhone:** add *Associated Domains* `applinks:app.unipact.my` in Xcode and serve
  `/.well-known/apple-app-site-association` with your Team ID.

## Store listing checklist

- Name **UniPact**, short description, full description, category *Education*
- Screenshots: phone (and 12.9" iPad for the App Store if iPad is supported)
- Privacy policy URL: `https://app.unipact.my/privacy`
- Data safety (Play) / App Privacy (Apple): name, email, phone, university, bank details for payouts,
  photos/documents uploaded, approximate usage. No ads, no tracking, data not sold. Account deletion in the app.
- A test account for the reviewers (a student on the pilot list, with a club) and a note on how to reach Campus
- Content rating questionnaire (Play), age rating (Apple)
