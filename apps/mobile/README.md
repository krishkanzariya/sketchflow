# Android delivery

Android phones are the primary target for SketchHelper v1. The app ships as an
**installable PWA** first: the same React app in [`apps/web`](../web) opens
full-screen from the home screen, keeps the camera/gallery flow, and updates
without an app-store review. A Trusted Web Activity (TWA) wrapper is the
documented path to Google Play once the hosted PWA is live.

No Android project is committed yet. The Android SDK is not part of this
workspace, and a half-generated Gradle project would be harder to maintain than
the four Bubblewrap commands below.

## What is already Android-first

- Web app manifest with `display: standalone`, portrait orientation, scope,
  maskable icons and an explicit app id.
- `beforeinstallprompt` capture plus an in-app **Install app** banner. The
  banner is hidden in standalone mode and after the user dismisses it.
- Android hardware-back handling: the viewer and processing screens push one
  in-app history entry, so back returns to upload instead of closing the app.
- Camera-first upload: **Take a photo** uses `<input capture="environment">`;
  the gallery picker is one tap away. On phones the upload card is the first
  thing on the page, before the marketing copy.
- Safe-area padding for gesture bars and notches, 44 px touch targets, a fixed
  bottom step bar in the viewer, and swipe/double-tap/drag canvas gestures.
- Workbox service worker: app shell precached; `/files` artwork uses
  NetworkFirst with a 24-hour cache. Processing itself is server-side and
  needs a connection.

## Install on a phone (no store)

1. Deploy the PWA over **HTTPS** with `/api` and `/files` on the same origin
   (or set `VITE_API_BASE` and configure `SKETCHHELPER_CORS_ORIGINS`).
2. Open the site in Chrome on Android.
3. Tap **Install app** in the SketchHelper banner, or Chrome's ⋮ menu →
   **Add to Home screen** / **Install app**.
4. Launch from the home screen. It opens standalone, in portrait, without
   browser chrome.

The install prompt only appears on HTTPS (or `localhost`). Testing over a plain
LAN IP will load the app but will not offer installation; use a tunnel or a
staging deploy.

## Google Play via TWA

A TWA is a thin Android shell that opens the hosted PWA in a Chrome-backed
activity. It keeps the web update cycle and needs no Capacitor plugins.

Prerequisites: Node 20+, JDK 17, Android SDK/build tools, and a signing key.

```bash
npm install -g @bubblewrap/cli

# Run this outside the repo, or in an ignored directory.
mkdir -p /tmp/sketchhelper-twa && cd /tmp/sketchhelper-twa
bubblewrap init --manifest https://sketch.example.com/manifest.webmanifest
bubblewrap build
```

Bubblewrap asks for the package id (for example
`com.sketchhelper.app`), app name, signing key and display mode. Keep:

- `startUrl` `/`
- `scope` `/`
- `display` `standalone`
- `orientation` `portrait`
- the 192/512 icons and the maskable icon

### Digital Asset Links

Without asset links the TWA shows a browser address bar. Publish
`https://sketch.example.com/.well-known/assetlinks.json`:

```json
[
  {
    "relation": ["delegate_permission/common.handle_all_urls"],
    "target": {
      "namespace": "android_app",
      "package_name": "com.sketchhelper.app",
      "sha256_cert_fingerprints": ["AA:BB:CC:...:FF"]
    }
  }
]
```

Use the SHA-256 fingerprint of the **upload** key from Play Console (and the
local signing key for sideloaded builds). Verify with Google's
[Statement List Tester](https://developers.google.com/digital-asset-links/tools/generator).

### Play Console checklist

- [ ] Hosted PWA passes Lighthouse installability and has a stable HTTPS origin
- [ ] `assetlinks.json` served with `application/json`, no redirects
- [ ] App bundle signed; upload key backed up
- [ ] Privacy policy URL (uploads are deleted after 24 hours; no accounts)
- [ ] Data safety form: photos are uploaded for processing, not retained
- [ ] Store listing screenshots at phone and 7"/10" tablet sizes
- [ ] Content rating and target API level current
- [ ] Test the internal-track build on a real device, including hardware back

## Capacitor alternative

Use Capacitor only if native plugins become necessary (for example background
upload or on-device inference). It adds a Gradle project and a sync step for
every web build:

```bash
cd apps/mobile
npm init -y
npm install @capacitor/core @capacitor/cli @capacitor/android
npx cap init SketchHelper com.sketchhelper.app --web-dir=../web/dist
npx cap add android
```

`capacitor.config.ts`:

```ts
import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.sketchhelper.app",
  appName: "SketchHelper",
  webDir: "../web/dist",
  server: {
    // Dev only: allow http to a LAN API. Use https in production.
    androidScheme: "http",
    cleartext: true,
  },
};

export default config;
```

Then `cd apps/web && npm run build`, and
`cd apps/mobile && npx cap sync android && npx cap open android`.

## API connectivity

A native or installed build does not get the Vite dev proxy. Prefer one origin:

- **Production:** frontend and API under the same HTTPS host; leave
  `VITE_API_BASE` empty. This keeps cookies/CORS out of the picture and lets
  the service worker cache `/files`.
- **Split origin:** set `VITE_API_BASE=https://api.example.com` at build time and
  configure `SKETCHHELPER_CORS_ORIGINS`.
- **Device + laptop development:** run Vite with `npm run dev -- --host`, open
  `http://<laptop-ip>:5173` on the phone (API proxy stays on the laptop), or use
  `adb reverse tcp:8000 tcp:8000` with `VITE_API_BASE=http://localhost:8000`.
  Cleartext HTTP is for development only.

## Before shipping

- [ ] HTTPS API and artwork URLs
- [ ] Retention/privacy copy matches the deployment
- [ ] Offline behaviour: app shell cached, artwork requires network
- [ ] Camera/photo permissions declared if a native wrapper is used
- [ ] Safe-area insets tested on a notched device and with 3-button navigation
- [ ] App icons generated from `apps/web/public/icons/icon-512.png`
- [ ] Upload size limits respected by the server and the picker
- [ ] Hardware back tested from processing, viewer, export menu and install banner
