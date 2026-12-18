# Architecture

SketchHelper is a small monorepo with one Python service and one React client.
Android phones are the primary target: the client ships as an installable PWA,
with a TWA/Capacitor wrapper as the later store path. The service owns all
computer vision and export work.

```
┌─────────────────────────────┐        multipart POST        ┌──────────────────────────────┐
│ apps/web (React + Vite PWA) │ ───────────────────────────▶ │ services/api (FastAPI)       │
│                             │                              │                              │
│ upload / options            │ ◀─── poll status/progress ── │  jobs.process_project        │
│ processing screen           │                              │    └─ pipeline.run_pipeline  │
│ step viewer + exports       │ ◀─── /files/… SVG + PNG ──── │  storage (filesystem)        │
└─────────────────────────────┘                              └──────────────────────────────┘
                                                                     │
                                                                     ├─ export.py → PDF/ZIP/GIF
                                                                     └─ 24 h retention sweep
```

## Backend service

| Module | Responsibility |
| --- | --- |
| `main.py` | FastAPI app, validation, routes, static `/files` mount, CORS, lifespan cleanup |
| `jobs.py` | Background job wrapper: writes progress, converts pipeline output to public URLs, records errors |
| `storage.py` | UUID project directories, atomic `project.json` writes, listing, deletion, expiry |
| `export.py` | PDF (one SVG page per step), ZIP (SVG+PNG+metadata), GIF timelapse |
| `pipeline/` | Pure-ish image pipeline; see below |
| `tests/` | Synthetic portrait fixture + API lifecycle and ladder tests |

### Request lifecycle

1. `POST /api/projects` validates form fields, size and image decoding.
2. The upload is EXIF-corrected and stored as `input.jpg` (max 2048 px long
   edge) while the response returns `202` with a queued project.
3. FastAPI runs `jobs.process_project` after the response. It updates
   `project.json` with `processing` + percentage at each stage.
4. The pipeline writes cumulative `step_NN.svg` and `step_NN.png` files and
   returns public metadata. The job marks the project `done`.
5. The client polls `GET /api/projects/{id}`; once done it fetches
   `/api/projects/{id}/steps` and opens the viewer.
6. Any exception is caught at the job boundary: the project becomes `error`
   with a friendly message instead of crashing the worker.
7. A retention sweep runs at startup and on each new upload, deleting projects
   whose `project.json` mtime is older than `SKETCHHELPER_RETENTION_HOURS`.

### Pipeline

`pipeline/runner.py` orchestrates the stages and updates progress:

```
preprocess → segment → classify → build ladder (guides → masses → structure →
line art → tone → colour) → render steps
```

#### Preprocess (`preprocess.py`)
- Decodes with Pillow, honours EXIF orientation, flattens transparency to white.
- Downscales to `LONG_EDGE` (1024 by default), applies light denoising and CLAHE
  local contrast, returns an RGB `Context` plus the original dimensions.

#### Segmentation (`segment.py`)
- Default is OpenCV GrabCut initialised with probable foreground/background
  priors (centre, face rectangles, skin mask, border).
- If `rembg` is importable or explicitly requested, its U²-Net mask is preferred
  (one-time model download outside this repo).
- Failures never raise: the pipeline falls back to a soft centre mask.
- `classify.py` replaces the mask with the full frame for places, because a
  single GrabCut blob would omit the sky, water and background.

#### Classification (`classify.py`)
CPU-only heuristic, no model download:
- Haar frontal faces, gated by portrait aspect ratio and skin coverage.
- HOG people detector as supporting evidence. A confident HOG box also anchors
  the head when the face is turned away or too small for Haar.
- Places require a mask that spans the frame (`span_x > 0.9`, `span_y > 0.75`)
  plus a bright, sky-like top band. The wide gate keeps a close animal from
  being classified as a landscape.
- Sky detection is texture-gated, so snow, rock and pale walls do not count as
  sky. The skyline follows the actual mountain/treetop silhouette.
- Anything else becomes animal. An explicit `subject_type` bypasses all of this
  and remains the manual escape hatch.

#### Construction (`anatomy.py`, `stages/guides.py`, `stages/masses.py`)
`plan(context)` builds one subject-aware mannequin before any strokes are made:

- **Person:** head/chin/eye/nose/mouth from the Haar face box, or from a
  confident HOG body box when no face is found; ribcage, pelvis, shoulder and
  hip joints, limb centre lines with tapered radii. Portrait and full-body
  modes use different head units.
- **Animal:** head, muzzle, ears, chest, haunch, body and leg tubes. The far
  side is drawn lighter.
- **Place:** horizon, the measured skyline silhouette, waterline and a mirrored
  reflection below the horizon. The old perspective X is gone; ridge and
  reflection carry the construction.
- **Generic:** largest mask masses, centre axis and gesture line.

Guides add the bounding box, centre axis, thirds/quarters, gesture line and the
place horizon. Masses turn the plan into ellipses, boxes and limb tubes.
Structure adds contour landmarks and a simplified outer contour. Strokes carry
`gb`, `ga`, `gd`, `gg`, `gh`, `mp`, `ms`, `sl`, `sc` prefixes so the ladder can
show/hide them deliberately.

#### Line art (`stages/lineart.py`)
- XDoG (extended difference of Gaussians) extracts soft ink edges; Canny is the
  fallback when the edge coverage is implausible.
- Small components are removed, gaps bridged, then contours are simplified
  (Ramer–Douglas–Peucker) and Chaikin-smoothed.
- A guaranteed silhouette stroke (for non-places) keeps the drawing readable
  even when edges are sparse. Strokes are ordered for a natural drawing order.
- Stroke width scales with image size and `pencil`/`ink` style.

#### Tone and colour (`stages/tone.py`, `stages/colour.py`)
- Tone: bilaterally smoothed, downscaled quantisation into a small number of
  luminance bands; each band becomes a polygon with a guaranteed base wash.
- Colour: k-means in Lab space, small-region cleanup, palette extraction,
  hole-free vector polygons and a base fill.
- Both stages intentionally drop construction IDs from the visible stack: once
  the clean drawing begins, the scaffolding is conceptually erased.

#### Ladder (`ladder.py`)
Six recipes (6/10/14 × colour/no-colour) assemble cumulative snapshots:

- 6 steps: reference → guides → masses → line art → tone → final.
- 10 steps: adds gesture, primary/secondary masses, landmarks, contour and a
  separate line-art step.
- 14 steps: further splits bounding/divisions, major/detail line art, and
  large/mid/detail tone or a separate colour and final colour step.
- Every step also carries a `phase` from the artist workflow: **Frame & focal
  point**, **Primary masses**, **Secondary shapes**, **Refine edges & line
  weight**, **Texture, value & detail**. The viewer shows the phase chip and a
  five-segment progress rail; the copy is written per subject and per phase.
- Each step stores visible stroke IDs, newly added stroke IDs, fill polygons,
  title and instruction. New strokes render in blue; previous strokes fade.
- Construction-only prefixes are filtered out of line-art/tone/colour steps by
  design, so tests assert `new ⊆ visible` rather than strict monotonic growth.

#### Render (`render.py`)
- SVG per step: paper background, optional reference photo underlay, fills in
  back-to-front order, then strokes. Old strokes use the normal ink colour at
  reduced opacity; new strokes use the highlight colour.
- PNG via CairoSVG at a capped width, used for thumbnails, PDF embedding and
  GIF frames.

### Storage model

```
data/
└─ projects/
   └─ <uuid>/
      ├─ project.json        # atomic metadata (status, progress, steps, palette)
      ├─ input.jpg
      ├─ step_01.svg
      ├─ step_01.png
      └─ …
```

- UUIDs are validated before filesystem access, preventing path traversal.
- `project.json` is written to a temp file then `os.replace`d, so pollers never
  see partial JSON.
- This is deliberately a single-node store. SQLite/Postgres + object storage is
  a later scaling step; the storage module boundary keeps that change local.

### API conventions

- All JSON fields are camelCase; form fields are snake_case.
- `POST /api/projects` → `202` queued; repeated polling is safe.
- Processing errors return `status: "error"` and a display-safe `error`.
- Invalid IDs/unknown projects → `404`; invalid options → `422`; oversized
  uploads → `413`; non-images → `415`.
- `/files` serves only project directories created by the service.
- CORS defaults to `*` for local/self-hosted use; tighten it in deployment.

## Web app

```
src/
├─ main.tsx / App.tsx        screen switch
├─ components/
│  ├─ HomeScreen.tsx         upload, drag/drop, camera input, options, history
│  ├─ ProcessingScreen.tsx   progress bar, stage list, tips, error state
│  ├─ ViewerScreen.tsx       step canvas, overlay, grid, zoom/pan, play, export
│  └─ Icon.tsx               inline icon set + brand mark
├─ store.ts                  Zustand store, polling, localStorage persistence
├─ api.ts                    typed fetch helpers, API base + asset URL resolution
├─ types.ts                  API response types
└─ utils.ts                  formatting, clamp, pointer helpers
```

- **State**: one Zustand store. Polling stops via a token when the user goes
  home, opens another project or starts a new upload.
- **Polling**: 900 ms interval against `GET /api/projects/{id}`; progress drives
  the processing screen. On success, `/steps` is fetched once and cached in
  memory.
- **History**: the last 12 projects are stored in `localStorage` with a final
  step thumbnail and metadata. Artwork is server-owned and expires after 24 h.
- **Viewer**:
  - preloads each step SVG (vector) and PNG thumbnails;
  - layers the original photo under the step with an opacity slider;
  - rule-of-thirds overlay, photo-only compare toggle;
  - keyboard arrows/space/G/P/R, swipe navigation, double-tap zoom, wheel zoom,
    drag to pan when zoomed;
  - autoplay with a 1.5 s step interval;
  - a fixed bottom step bar on phone widths with the step title, phase and
    prev/next targets; tapping the title scrolls the canvas back into view;
  - export links call the API on demand.
- **Responsive / Android-first**: on phones the upload card comes before the
  marketing copy, camera is the primary action, and the viewer uses safe-area
  padding plus a fixed bottom bar. Desktop keeps the two-column hero and sticky
  viewer sidebar.
- **Android install**: `pwa.ts` captures `beforeinstallprompt` at module scope
  and `InstallBanner` offers installation until accepted or dismissed. The
  banner is hidden in standalone mode. The store pushes one in-app history
  entry when leaving home, so Android back returns to upload instead of closing
  the PWA.
- **PWA**: `vite-plugin-pwa` generates a Workbox service worker, precaches the
  app shell and uses NetworkFirst for `/files` artwork. The manifest declares
  an id, scope, standalone display, portrait orientation, categories and
  maskable icons. Installable on Android/iOS/desktop.
- **API base**: same-origin by default (dev proxy, production reverse proxy).
  `VITE_API_BASE` supports a split deployment at the cost of CORS setup.

## Android delivery

The v1 Android build is the installable PWA served over HTTPS. Chrome installs
it to the home screen in standalone portrait mode; the in-app banner uses the
deferred `beforeinstallprompt` event. The API and artwork must share the PWA
origin (or be configured through `VITE_API_BASE` + CORS), and processing needs
a network connection because the pipeline is server-side.

For Google Play, `apps/mobile/README.md` documents a Trusted Web Activity built
with Bubblewrap, including the Digital Asset Links file and signing checklist.
Capacitor remains the alternative if native plugins are needed. No Android
project is committed until there is a hosted origin and signing key.

## Exports

| Format | Implementation | Contents |
| --- | --- | --- |
| PDF | CairoSVG `svg2pdf`, merged with pypdf | one page per cumulative step |
| ZIP | Python `zipfile` | `steps/*.svg`, `steps/*.png`, `reference.jpg`, `steps.json`, `README.txt` |
| GIF | Pillow | PNG frames at ≤ 720 px wide, longer hold on reference/final |

Exports are generated on demand per request; nothing is cached on disk. That
keeps the retention model simple and avoids stale files.

## Privacy and security

- No accounts, cookies or third-party analytics.
- Uploads and renders are deleted after 24 hours (configurable, `0` disables).
- Project IDs are unguessable UUIDs; static file paths are isolated per project.
- Upload size, MIME type and decodability are validated.
- SVG content is generated from extracted strokes and embedded data URIs, not
  from user-supplied markup. Photos are embedded as data URIs in the reference
  step only.
- The default CORS `*` and lack of auth are suitable for a local self-hosted
  instance; add a reverse-proxy gateway, auth and rate limiting before exposing
  it to the public internet.

## Performance

- Processing resizes to 1024 px long edge before vision work; a typical photo
  runs in a few seconds on a laptop CPU.
- PNG rendering is capped; thumbnails use the same files.
- The viewer loads one SVG plus a strip of PNG thumbnails, so step switching is
  effectively instant after the first view.
- Playback uses a plain timeout loop and CSS opacity/transform transitions.

## Testing

- **Backend**: pytest fixture builds a synthetic portrait; tests cover every
  6/10/14 × colour/no-colour ladder, XML validity, fill coverage, silhouette
  presence, auto-classification of the three CC0 samples, API lifecycle,
  validation errors, deletion, exports and retention. Background jobs are
  polled to completion rather than assumed synchronous.
- **Frontend**: Vitest covers formatting and view helpers; TypeScript strict
  build catches component/API contract regressions. Manual browser QA covers
  upload → processing → viewer → export on phone and desktop widths.
- **Golden-set visual diffs** are planned; there is no tolerance-based image
  comparison yet.

## Future work

- MediaPipe Pose/Face landmarks and part segmentation to replace the HOG/Haar
  head anchors and improve hands, held props and occluded limbs.
- Animal part splitting from contour cues and a learned gesture line.
- Region-boundary line art for places and a more robust waterline estimator.
- A small learned classifier behind the same `classify()` interface.
- Queue-based job processing, SQLite/Postgres metadata, object storage.
- TWA packaging for Google Play; Capacitor only if native plugins are needed.
- Playwright end-to-end tests and golden-image regression tests on phone widths.
