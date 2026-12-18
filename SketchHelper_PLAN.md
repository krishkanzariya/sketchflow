# SketchHelper: Project Plan

> Planning document only. Nothing here is implemented yet. Written so an agentic IDE (Antigravity) can build it phase by phase.

## 1. Vision

Upload a photo of a **person, animal or place**. The app returns an ordered series of images that teach you to draw it, the way an artist builds a drawing:

1. Big proportions and guidelines
2. Simple shapes (circles, ellipses, boxes, triangles) and construction lines
3. Refined structure
4. Final clean line sketch
5. Tonal shading (values)
6. Flat colour, then final colour

Works on **mobile and desktop**. The user can view steps one by one, overlay them on the photo, draw along, and export everything.

## 2. Core user flow

1. Open app, pick or capture a photo.
2. Choose subject type (auto-detected, user can override): Person, Animal, Place.
3. Choose options: number of steps (6 / 10 / 14), style (pencil / ink), include colour (yes/no).
4. Processing screen (progress bar per pipeline stage).
5. **Step viewer**: swipe or arrow keys through steps. Each step shows:
   - the cumulative drawing so far (older strokes faded grey)
   - the **new** strokes of this step highlighted in a bright colour
   - a one-line instruction ("Draw an oval for the head, tilted 10 degrees")
6. Tools in the viewer: overlay on original (opacity slider), grid toggle, zoom/pan, play-as-animation, compare with photo.
7. Export: PDF worksheet, PNG set, ZIP, animated GIF/MP4 timelapse.

## 3. Key design decision: vector-first output

Every step is generated as **SVG** (strokes with order, colour, width), then rasterised to PNG when needed. Reasons:
- Sharp at any zoom, tiny files
- "New strokes vs old strokes" highlighting is trivial
- Stroke-by-stroke animation comes for free (SVG path drawing order)
- Easy export to PDF

Colour stages use raster/vector fills layered under the line art.

## 4. Architecture

```
 Client (React + TS, PWA)            Backend (Python, FastAPI)
 ┌────────────────────────┐   HTTP   ┌───────────────────────────────┐
 │ Upload / Camera        │ ───────► │ POST /projects (image)        │
 │ Step viewer + overlay  │          │ Job queue (RQ/Celery or async)│
 │ Draw-along canvas      │ ◄─────── │ Pipeline -> steps (SVG + PNG) │
 │ Export, local history  │  JSON    │ GET /projects/{id}/steps      │
 └────────────────────────┘          └───────────────────────────────┘
   wrapped by Capacitor (iOS/Android)      Storage: local disk / S3
   wrapped by Tauri (Windows/Mac/Linux)    Photos auto-deleted after N hours
```

**Why this split:** the computer-vision ecosystem (OpenCV, MediaPipe, scikit-image, ONNX models) is strongest in Python. One web codebase serves mobile and desktop via Capacitor and Tauri wrappers.

**Later option (Phase 6):** move the lighter stages on-device with OpenCV.js + ONNX Runtime Web so it works offline.

## 5. The processing pipeline (heart of the project)

Pluggable stages, each taking a shared `Context` (image, mask, landmarks, accumulated strokes) and returning new strokes plus an instruction string.

### 5.0 Shared preprocessing
- Fix EXIF orientation, resize (long edge ~1024 px), denoise lightly.
- **Subject segmentation**: U2-Net / rembg or MediaPipe Selfie/Image Segmenter, giving a subject mask and background.
- **Subject-type classifier**: lightweight model (e.g. MobileNet/CLIP zero-shot: "a person", "an animal", "a landscape or building"). User can override.

### 5.1 Strategy per subject type

| Stage | Person | Animal | Place |
|---|---|---|---|
| Guides | Bounding box, vertical centre axis, head-unit proportion grid | Bounding box, spine/gesture line from mask medial axis | Horizon line, vanishing points (Hough / LSD line clustering), thirds grid |
| Primitives | From **MediaPipe Pose + Face Mesh**: head oval, torso box, limb cylinders, joint circles | Ellipse fitting on mask parts (body, head, haunch) via k-means on mask pixels + `cv2.fitEllipse`; legs as tapered lines | Dominant large masses as polygons (k-means regions, Douglas-Peucker simplification), perspective box lines |
| Structure | Face cross lines (eye line, nose, mouth), hands/feet blocks | Eye, ear, muzzle shapes, leg joints | Windows/doors/trees as sub-blocks, depth layers (foreground / mid / background) |
| Line art | Edge map (XDoG or Informative-Drawings model) masked to subject, cleaned | Same, fur-aware simplification | Same, with perspective-consistent line preference |
| Tone | 3 to 5 value posterisation (grayscale quantise) | Same | Same, sky/ground separated |
| Colour | k-means palette (6 to 10 colours), flat fills | Same | Same |
| Final | Smoothed colour with details blended | Same | Same |

### 5.2 Universal step ladder (default 10 steps)

1. Reference view: photo with grid and thumbnail
2. Bounding box + centre axis + proportion marks
3. Gesture / line of action (or horizon + perspective lines)
4. Largest shapes (head, body mass / big building blocks)
5. Secondary shapes (limbs, ears, windows)
6. Connect shapes, mark landmarks (eye line, joints)
7. Contour refinement: replace shapes with real outlines
8. Clean final line sketch (the "last photo of the sketch")
9. Tonal shading blocks
10. Flat colours, then final coloured result (optionally 10 and 11 separate)

Step count option (6 / 10 / 14) merges or splits stages.

### 5.3 Making steps "drawable by a human"
- **Stroke simplification**: cap number of strokes per step (e.g. 5 to 15) so each step is achievable.
- **Stroke ordering**: large to small, top-left to bottom-right inside each group.
- **Ramer-Douglas-Peucker + curve fitting** (Bezier) so lines look hand-drawn, not pixel-jagged.
- **Instruction text** generated from templates per stage and per subject type (no LLM required in v1).
- Optional later: LLM-written, photo-aware tips ("the left ear is slightly higher than the right").

## 6. Tech stack

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React + TypeScript + Vite, PWA | Zustand for state, Tailwind for UI |
| Canvas / viewer | SVG rendering + HTML canvas for draw-along | Pointer events (works with touch, mouse, stylus) |
| Mobile | Capacitor (Android first, iOS later) | Camera plugin, file share |
| Desktop | Tauri | Light, small installers |
| Backend | Python 3.11, FastAPI, Uvicorn | |
| CV / ML | OpenCV, scikit-image, scikit-learn, MediaPipe, rembg / ONNX Runtime, NumPy | Prefer Apache/MIT licensed models |
| Vector | `svgwrite` or custom SVG builder, `cairosvg` for PNG/PDF | |
| Jobs | FastAPI BackgroundTasks first, then RQ + Redis if needed | |
| Storage | Local filesystem (dev), S3-compatible (prod) | Auto-delete uploads |
| Tests | pytest (backend), Vitest + Playwright (frontend) | |

## 7. Repository layout

```
sketchhelper/
├─ apps/
│  ├─ web/                  # React PWA (shared by mobile + desktop)
│  ├─ mobile/               # Capacitor config
│  └─ desktop/              # Tauri config
├─ services/
│  └─ api/
│     ├─ main.py            # FastAPI app
│     ├─ pipeline/
│     │  ├─ context.py      # shared Context + Stroke dataclasses
│     │  ├─ preprocess.py
│     │  ├─ segment.py
│     │  ├─ classify.py
│     │  ├─ stages/
│     │  │  ├─ guides.py
│     │  │  ├─ primitives_person.py
│     │  │  ├─ primitives_animal.py
│     │  │  ├─ primitives_place.py
│     │  │  ├─ structure.py
│     │  │  ├─ lineart.py
│     │  │  ├─ tone.py
│     │  │  └─ colour.py
│     │  ├─ ladder.py       # assembles stages into N steps
│     │  ├─ instructions.py # text templates
│     │  └─ render.py       # SVG/PNG/PDF output
│     └─ tests/
├─ samples/                 # test photos (people, animals, places; only photos you own or CC0)
├─ docs/
└─ PLAN.md
```

## 8. Data model (JSON)

```json
{
  "project": { "id": "uuid", "subjectType": "person|animal|place", "createdAt": "..." },
  "steps": [
    {
      "index": 3,
      "title": "Block in the head and torso",
      "instruction": "Draw an oval for the head and a rounded box for the chest.",
      "svgUrl": "/files/uuid/step_03.svg",
      "pngUrl": "/files/uuid/step_03.png",
      "newStrokeIds": ["s12","s13"],
      "strokeCount": 6
    }
  ]
}
```

API: `POST /projects`, `GET /projects/{id}`, `GET /projects/{id}/steps`, `GET /projects/{id}/export?format=pdf|zip|gif`, `DELETE /projects/{id}`.

## 9. Phased roadmap

### Phase 0: Foundations (1 to 2 days)
- Monorepo, linting, CI, FastAPI "hello", React shell, sample photo set.
- **Done when:** web app uploads an image and the API echoes it back.

### Phase 1: Line-art core, subject-agnostic (3 to 5 days)
- Preprocess, segmentation, edge-based clean sketch, tone posterisation, k-means colour.
- Output the *last four* steps (sketch, tone, flat colour, final).
- **Done when:** any photo gives four correct end-stage images.

### Phase 2: Construction steps, generic (4 to 6 days)
- Bounding box, centre axis, grid, contour polygon simplification, ellipse/box fitting from the mask, stroke ordering, ladder assembly.
- **Done when:** a 10-step series is produced for any single-subject photo.

### Phase 3: Subject-specific intelligence (5 to 8 days)
- Person: MediaPipe pose + face landmarks.
- Animal: part splitting + gesture line.
- Place: perspective lines and mass blocking.
- Classifier + manual override.
- **Done when:** each of the three types has a clearly better result than the generic path on the sample set.

### Phase 4: Real UI (4 to 6 days)
- Step viewer, new-stroke highlight, overlay slider, grid, zoom/pan, animation, history.
- **Done when:** a non-technical user can finish the whole flow on phone and laptop.

### Phase 5: Packaging and export (3 to 4 days)
- Capacitor Android build, Tauri desktop build, PDF/ZIP/GIF export, upload auto-deletion.

### Phase 6: Polish and extras
- Draw-along canvas with feedback (compare user's drawing to the step).
- Camera "trace on paper" mode (show step as overlay while you draw on real paper).
- Offline on-device processing (ONNX Runtime Web).
- Difficulty levels, style presets, LLM-written tips.
- Optional: diffusion/ControlNet cleanup for stylised line art (heavy; only if quality demands it).

## 10. Quality and testing

- **Golden-set tests:** 20 to 30 sample photos (people, animals, places) with saved expected outputs; visual diff tolerance.
- **Metrics:** steps produced, strokes per step within limits, final sketch vs photo edge overlap (IoU), runtime per image.
- **Performance targets:** under 10 s per image on a normal CPU server; viewer at 60 fps on a mid-range phone.
- **Failure handling:** multiple subjects, tiny subject, blurry or dark photo, no detectable subject (fall back to generic pipeline with a friendly message).

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Construction shapes look wrong or unnatural | Start with landmark-driven person case; keep generic fallback; golden-set review |
| Too many strokes overwhelm learners | Hard cap per step, ordering rules, difficulty setting |
| Model licences | Use Apache/MIT models (U2-Net, MediaPipe, SAM variants); record licences in `docs/` |
| Privacy of uploaded photos | Process then delete; no training on uploads; HTTPS only; local-only mode in Phase 6 |
| Slow processing on mobile network | Downscale before upload; job progress polling |
| Scope creep | Ship Phase 1 to 4 as MVP; everything else is Phase 6 |

## 12. Open decisions (defaults chosen so work can start)

1. **Backend vs on-device first?** Default: backend (Python) first.
2. **Mobile priority:** Default: Android first, iOS later.
3. **Accounts / cloud history?** Default: no accounts; history stored locally on the device.
4. **Monetisation / hosting:** Default: undecided; build self-hostable.
5. **Name:** working title "SketchHelper".

## 13. How to hand this to Antigravity

Suggested order of agent tasks (one per prompt, each with acceptance criteria from the phase above):

1. "Scaffold the monorepo from section 7 with FastAPI health route, Vite React PWA, and CI."
2. "Implement `preprocess.py`, `segment.py` and the Context/Stroke dataclasses with unit tests."
3. "Implement `lineart.py` + `tone.py` + `colour.py` and an endpoint that returns the four end-stage images."
4. "Implement `guides.py` and generic contour-to-primitives stages plus `ladder.py` for a 10-step series."
5. "Build the step viewer UI with new-stroke highlighting, overlay slider and animation."
6. "Add person landmarks (MediaPipe) stage; then animal; then place."
7. "Wrap with Capacitor and Tauri; add export."

Give Antigravity this file as context, ask it to work one phase at a time, and review the golden-set images after every phase before moving on.
