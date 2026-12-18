# SketchFlow

Turn any photo into a step-by-step drawing tutorial — progressing from clean geometric primitives and construction lines to anatomical/object landmarks, open-stroke line art, tonal shading, and colour.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![YOLOv8](https://img.shields.io/badge/YOLOv8--seg-Ultralytics-00FFFF)
![MediaPipe](https://img.shields.io/badge/MediaPipe-1.4-0097A7)

---

## Table of Contents

- [Features](#features)
- [Demo & Screenshots](#demo--screenshots)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Installation & Running](#installation--running)
- [Usage Examples](#usage-examples)
- [Contributors](#contributors)
- [Development Note](#development-note)

---

## Features

- **Coarse-to-fine drawing ladders (6 / 10 / 14 steps):**
  - Reference study -> bounding frames & axes -> primary geometric primitives -> secondary shapes -> detected landmarks -> refined contour -> open-stroke line art -> tonal value blocks -> flat colour.
- **ML-assisted object & landmark detection:**
  - **YOLOv8n-seg** instance segmentation for multi-object and subject masks (with GrabCut & Lab border-segmentation fallback).
  - **MediaPipe FaceLandmarker & PoseLandmarker** for accurate placement of eyes, eyebrows, nose, lips, jawline, and body joints.
- **Geometric primitive fitting:** Fits circles, ellipses, rotated rectangles, triangles, and simplified polygons per object by highest IoU, keeping early construction steps crisp and non-wobbly.
- **Skeletonised open-stroke line art:** Uses `skimage.morphology.skeletonize` and 8-connected skeleton tracing (`trace_skeleton`) to produce clean open strokes instead of double-walled contour loops.
- **Pencil & Ink styles:** Distinct graphite (`pencil`) and bold jet-black (`ink`) rendering with optional flat colour.
- **Android-first PWA & Exports:** React + TypeScript + Vite PWA with swipe/step viewer, photo overlay, and **PDF worksheet**, **ZIP (SVG + PNG)**, and **animated GIF** exports.

---

## Demo & Screenshots

Sample inputs are included in [`samples/`](samples/) (`person.jpg`, `animal.jpg`, `place.jpg`). Run the CLI or web app to generate `step_01.png` through `step_10.png` (and `timelapse.gif`) showing the progressive construction from primitives to finished artwork.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend API** | Python 3.12, FastAPI, Uvicorn, Pydantic, BackgroundTasks |
| **Computer Vision & ML** | OpenCV (`opencv-python-headless`), Ultralytics YOLOv8n-seg, MediaPipe (`face_landmarker`, `pose_landmarker_lite`), scikit-image, scikit-learn, SciPy, NumPy |
| **Vector & Export** | SVG generation, CairoSVG (PNG/PDF), Pillow (GIF), pypdf |
| **Frontend PWA** | React 18, TypeScript 5.7, Vite 6, Tailwind CSS, Zustand, `vite-plugin-pwa`, Vitest |

---

## Project Structure

```text
.
├── apps/
│   ├── web/                 # React + TypeScript + Vite PWA
│   ├── mobile/              # Android TWA / Capacitor notes
│   └── desktop/             # Tauri wrapper notes
├── docs/                    # Architecture, decisions, licenses
├── qa/                      # Mobile QA helpers
├── samples/                 # CC0 test images & attribution
├── scripts/
│   └── run_sketchflow.py    # CLI runner for step generation & GIF export
├── services/
│   └── api/
│       ├── main.py          # FastAPI routes & static file serving
│       ├── jobs.py          # Background job runner & progress tracking
│       ├── storage.py       # Atomic JSON project store
│       ├── export.py        # PDF / ZIP / GIF builders
│       ├── config.py        # Env-configurable thresholds & settings
│       ├── pipeline/
│       │   ├── primitives.py    # Geometric primitive fitter (circle/ellipse/rect/tri/poly)
│       │   ├── landmarks_mp.py  # MediaPipe Face & Pose landmark detector
│       │   ├── segment.py       # YOLOv8-seg + GrabCut + multi-object segmentation
│       │   ├── classify.py      # Subject classifier (person / animal / place / generic)
│       │   ├── anatomy.py       # Subject construction planner
│       │   ├── skeleton.py      # 1-px skeleton tracer
│       │   ├── ladder.py        # 6 / 10 / 14 step builder
│       │   ├── render.py        # SVG & PNG renderer
│       │   └── stages/          # guides, masses, lineart, tone, colour
│       └── tests/           # pytest unit & integration tests
├── CONTRIBUTORS.md
├── DEVELOPMENT_HISTORY.md
└── Makefile
```

---

## Installation & Running

### Prerequisites
- Python 3.11+ (3.12 recommended)
- Node.js 20+
- `libcairo2` (system Cairo library for `cairosvg`)

### 1. Backend Setup & Run

```bash
cd services/api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

> **Optional ML model files** (for MediaPipe landmarks and YOLOv8n-seg): place `face_landmarker.task`, `pose_landmarker_lite.task`, and `yolov8n-seg.pt` in `services/api/models/`. Without them, the pipeline falls back to OpenCV Haar/HOG + GrabCut.

### 2. Frontend Setup & Run

```bash
cd apps/web
npm install
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api` and `/files` to `http://127.0.0.1:8000`).

### 3. Run Tests

```bash
cd services/api && .venv/bin/python -m pytest
cd apps/web && npm test && npm run build
```

---

## Usage Examples

### CLI

```bash
services/api/.venv/bin/python scripts/run_sketchflow.py samples/person.jpg \
  -o out_steps --steps 10 --style pencil --gif
```

### HTTP API

```bash
curl -F "file=@samples/person.jpg" \
     -F "subject_type=auto" \
     -F "step_count=10" \
     -F "style=ink" \
     -F "include_colour=true" \
     http://localhost:8000/api/projects
```

---

## Contributors

| Developer | GitHub | Focus Areas |
| --- | --- | --- |
| **Krish Kanzariya** | [@krishkanzariya](https://github.com/krishkanzariya) | FastAPI backend, project storage, exports, ML segmentation & primitive fitting, CLI |
| **Rahi Kheni** | [@rahikheni027](https://github.com/rahikheni027) | React + TypeScript PWA, drawing stages & anatomy ladder, samples & test suite |

See [CONTRIBUTORS.md](CONTRIBUTORS.md) for the full module breakdown.

---

## Development Note

Built during a 10-working-day internship at **WeeTech Solution Pvt Ltd, Surat, Gujarat** (**7 December 2026 – 18 December 2026**). Both developers worked together on a shared workstation; **Google Antigravity** was used to assist with completing parts of the code, primitive fitting, ML integration, and tests. See [DEVELOPMENT_HISTORY.md](DEVELOPMENT_HISTORY.md) for the day-by-day log.
