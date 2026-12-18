# Design decisions

Short architecture decision records. Each captures the context at the time so
later changes can be judged against the original trade-offs.

## ADR-001: Vector-first output (SVG)

**Context.** The product needs editable, scalable steps and drawable
instructions. A raster-only pipeline would bake in one resolution and make
highlighting/export need re-rendering.

**Decision.** Every stroke and fill is a vector primitive in an SVG. PNG is a
derived render used for thumbnails, PDF embedding and GIF frames.

**Consequences.** Steps scale cleanly on phones, exports stay small, and new
strokes can be styled by ID. The trade-off is vectorisation work (contour
simplification, ordering, hole-free fills) and occasional geometric artefacts.

## ADR-002: Filesystem storage for v0

**Context.** The plan anticipates SQLite/Redis, but the first milestone needs a
single self-hosted service with near-zero setup and easy inspection.

**Decision.** Store each project in `data/projects/<uuid>/` with an atomically
written `project.json`, artwork alongside it. Keep all access behind
`storage.py`.

**Consequences.** No database dependency; easy backup and debugging; retention is
a directory mtime sweep. It is single-node only, and listing scans directories.
Moving to SQLite/Postgres + object storage later should not leak outside the
storage module.

## ADR-003: FastAPI BackgroundTasks instead of a queue

**Context.** Processing takes seconds and the API must return immediately for a
responsive upload flow.

**Decision.** Run `jobs.process_project` as a FastAPI background task after the
`202` response. Persist progress in `project.json`; clients poll.

**Consequences.** Zero infrastructure and straightforward local development.
Tasks are in-process, so a restart loses in-flight work and multiple workers do
not share a queue. A Redis/Celery or arq worker is the scale-out path.

## ADR-004: GrabCut default, rembg optional

**Context.** Segmentation quality drives line art, but the default install
should stay small and CPU-only with no model downloads.

**Decision.** Use OpenCV GrabCut seeded by centre/face/skin/border priors. If
`rembg` is installed (or explicitly requested), prefer its U²-Net mask.

**Consequences.** Works offline after `pip install -r requirements.txt`, with
predictable runtime. Busy backgrounds and fine hair are weaker than a learned
matte. Users can opt into better quality with one extra dependency; failures
fall back to a soft centre mask.

## ADR-005: Heuristic classifier with manual override

**Context.** Person/animal/place branches matter for construction, but training
or downloading a classifier contradicts the Phase 0/1 dependency budget. The
plan explicitly allows a manual override.

**Decision.** Classify with Haar faces + portrait aspect + skin, HOG support,
and sky/horizon cues for places; otherwise animal. Thresholds are tuned against
the CC0 sample set. Explicit `subject_type` always wins.

**Consequences.** Deterministic, fast and CPU-only. It can misfire on unusual
compositions, especially animal faces that trigger Haar cascades and wide
bright scenes. The UI exposes the override, and the classifier interface is the
same one a Phase 3 model will implement.

## ADR-006: Generic construction ladder before landmarks

**Status.** Extended by ADR-012: the ladder is now subject-aware.

**Context.** MediaPipe pose/face landmarks would give anatomically credible
construction but add model assets and licensing review. The core product loop
(upload → ladder → viewer) can be validated without them.

**Decision.** Build a subject-agnostic ladder from mask-derived boxes, ellipses,
axes and contour landmarks. Split it into 6/10/14 recipes.

**Consequences.** All subject types work on day one and accept manual overrides;
poses are approximations rather than measured joints. Phase 3 replaces the
primitives per subject without changing the ladder contract.

## ADR-007: PWA first, Capacitor/Tauri later

**Status.** Refined by ADR-011: Android is the primary delivery target and the
PWA is the shipping Android app for v1.

**Context.** One UI must serve phones and desktops. Native wrappers add build
toolchains but little product value until the flow is proven.

**Decision.** Ship a responsive installable React PWA; document Capacitor and
Tauri wrapping for Phase 5. Do not commit half-configured native projects.

**Consequences.** Immediate testing on real phones via the browser and no app
store overhead. Camera/file access is mediated by the browser; offline
processing is not available (the API is remote).

## ADR-008: Flat quantised tone/colour, not stylised diffusion

**Context.** The output must be drawable step-by-step, deterministic and fast.
Diffusion/ControlNet cleanup is heavy and hard to explain as a lesson.

**Decision.** Use bilateral smoothing + luminance quantisation for tone and
k-means Lab quantisation for colour, vectorised into flat fills with a base
wash. Colour is optional.

**Consequences.** Fast, deterministic, hole-free results that look like colour
blocks rather than paintings. Stylisation remains an optional Phase 6 extra and
never blocks the core flow.

## ADR-009: No accounts, 24-hour retention

**Context.** The product is a self-hosted learning tool; account infrastructure
would dominate the first version.

**Decision.** Anonymous UUID projects, no cookies, and default deletion after
24 hours. Browser history is `localStorage` only.

**Consequences.** Low friction and a strong privacy story. History breaks after
the server deletes artwork (thumbnail fails gracefully), and projects cannot be
shared across devices. Auth is a deployment concern if the service is public.

## ADR-010: System fonts only

**Context.** The viewer is a PWA that should render offline and avoid layout
shift; bundling display fonts adds weight and licence surface.

**Decision.** Use an Iowan/Palatino/Georgia serif stack for display type and the
platform sans stack for UI. No web-font downloads.

**Consequences.** Zero font payload and reliable offline rendering, with slight
cross-platform typography differences. A licensed display face can be added
later after review.

## ADR-011: Android-first installable PWA

**Context.** Android phones are the primary target, but the product flow and
construction output are still changing quickly. A native wrapper adds Android
SDK, Gradle and signing toolchains plus store review latency before the lesson
quality is settled. The web app already supports the camera, touch gestures and
offline app-shell caching.

**Decision.** Ship the Android v1 as an installable PWA. Treat installation as
a first-class flow: standalone portrait manifest, maskable icons, an in-app
`beforeinstallprompt` banner, camera-first upload on phone widths, safe-area
padding, a fixed bottom step bar and one in-app history entry so hardware back
returns to upload instead of closing the app. Document a TWA (Bubblewrap) path
for Google Play once the hosted PWA and signing key exist; keep Capacitor as the
escape hatch for native plugins.

**Consequences.** One codebase, instant updates, no store account required to
start, and installation works from Chrome on Android. The trade-offs are no
Play Store listing at launch, installation depends on HTTPS and a same-origin
API, and processing still needs a connection because the API is remote. A TWA
can reuse the same build later; Digital Asset Links and signing become
deployment tasks rather than application rewrites.

## ADR-012: Subject-aware five-pass construction

**Context.** A mask-derived generic ladder produces shapes that are technically
correct but do not read like an artist's block-in. The lesson needs the human
order of work: frame the subject and choose a focal point, block the primary
masses, add secondary shapes, refine edges and line weight, then finish with
texture, value and detail. People, animals and places also need different
anatomy at each pass.

**Decision.** Build a plan per subject before the ladder:

- **Person:** head anchored to the Haar face centre, or to a confident HOG body
  box when the face is turned away; ribcage, pelvis, shoulder/hip joints, limb
  tubes and facial anchors.
- **Animal:** head, muzzle, ears, chest, haunch, body and leg tubes, with the
  far side lighter.
- **Place:** horizon, actual skyline silhouette, waterline and a mirrored
  reflection. Sky detection is texture-gated so snow and rock are not treated
  as sky; place classification requires a wide mask spanning the frame.
- **Generic:** largest masses, axis and gesture line.

Every ladder step carries a `phase` from the five-pass vocabulary, and the
instruction copy is written per subject and per phase. The old place
perspective X is removed; the ridge and reflection carry the construction.

**Consequences.** Construction reads like a teachable block-in and the viewer
can show phase progress. The cost is more heuristics and tuning per subject:
unusual crops, held props, busy backgrounds and four-legged poses can still
place a mass imperfectly. Manual subject override remains the escape hatch, and
the same `plan()`/`describe()` interfaces can later be backed by landmarks or a
learned model without changing the ladder contract.
