# Desktop wrapper (Tauri)

The desktop app is the same React PWA in [`apps/web`](../web). Install it from
the browser (Chrome/Edge **Install app**) or run the Vite build today. This
folder is the Phase 5 placeholder for a native Tauri shell; no Rust toolchain or
Tauri project is committed yet.

## Planned setup (Tauri v2)

```bash
# from apps/desktop
npm init -y
npm install -D @tauri-apps/cli
npx tauri init
```

Point Tauri at the web build:

- `frontendDist`: `../../apps/web/dist` (relative to `src-tauri`)
- `devUrl`: `http://localhost:5173`
- `beforeDevCommand`: `npm --prefix ../../apps/web run dev`
- `beforeBuildCommand`: `npm --prefix ../../apps/web run build`

Then:

```bash
cd apps/web && npm run build
cd ../desktop && npx tauri dev   # or: npx tauri build
```

## API options

1. **Remote API (simplest):** set `VITE_API_BASE=https://api.example.com` before
   building the web app. Tighten `SKETCHHELPER_CORS_ORIGINS` on the service.
2. **Local service:** require the Python API to run on `127.0.0.1:8000`. Package
   it later with PyInstaller as a Tauri sidecar, or ship a Docker compose stack.
3. **Same origin:** serve `apps/web/dist` from FastAPI (or a reverse proxy under
   one origin) and point Tauri at that origin.

Local-only delivery avoids uploading private photos and removes the 24-hour
retention question, at the cost of Python packaging and OpenCV/Cairo runtime
dependencies in the installer.

## Checklist before shipping

- [ ] Decide remote vs bundled local pipeline and document it in-app
- [ ] Code-sign the macOS/Windows installers
- [ ] Auto-update channel and signing keys
- [ ] Window minimum size tested with the two-column viewer
- [ ] Offline behaviour and error copy when the API is unreachable
- [ ] File-picker integration returns a path that can be sent as multipart
