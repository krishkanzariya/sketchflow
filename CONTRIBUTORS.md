# Contributors

This project was developed by **Krish Kanzariya** (`krishkanzariya`) and **Rahi Kheni** (`rahikheni027`) during their internship at **WeeTech Solution Pvt Ltd, Surat, Gujarat** (7 December 2026 – 18 December 2026).

## Module Ownership

| Module / Feature | Primary Contributor | Supporting Contributor | Evidence / Notes |
| --- | --- | --- | --- |
| FastAPI service, job queue, storage & exports (`services/api/main.py`, `jobs.py`, `storage.py`, `export.py`, `config.py`) | **Krish Kanzariya** | Rahi Kheni | Backend API endpoints, atomic JSON store, PDF/ZIP/GIF export builders. |
| React + TypeScript PWA (`apps/web/`, `apps/mobile/`, `apps/desktop/`, `qa/phone.html`) | **Rahi Kheni** | Krish Kanzariya | Upload flow, step-by-step SVG/PNG viewer, Zustand state, PWA manifest. |
| Drawing stages, anatomy & ladder (`anatomy.py`, `ladder.py`, `instructions.py`, `fills.py`, `skeleton.py`, `stages/*`) | **Rahi Kheni** | Krish Kanzariya | Five-pass drawing ladder, construction guides, tonal & colour fills. |
| ML segmentation, primitives & CLI (`segment.py`, `primitives.py`, `landmarks_mp.py`, `classify.py`, `render.py`, `scripts/run_sketchflow.py`) | **Krish Kanzariya** | Rahi Kheni | YOLOv8n-seg, MediaPipe Face/Pose landmarks, IoU primitive fitting, Pencil/Ink rendering, CLI. |
| Test suite & sample photos (`services/api/tests/*`, `samples/*`) | **Rahi Kheni** | Krish Kanzariya | API tests, pipeline tests, primitive/5-image tests, CC0 sample photos. |
| Documentation & CI (`README.md`, `CONTRIBUTORS.md`, `DEVELOPMENT_HISTORY.md`, `docs/*`, `CHANGELOG_AGENT.md`) | **Joint** | — | Co-authored documentation and internship history. |

> **AI Assistance Note:** **Google Antigravity** was used to assist with parts of the Stage 2 primitive fitting, skeletonised line art, MediaPipe/YOLOv8-seg integration, and test suite.
