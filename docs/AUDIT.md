# Phase 1 Pipeline Audit (`docs/DRAWING_SPEC.md` Compliance)

Audited against `docs/DRAWING_SPEC.md` (Sections 1, 3, 7, 9) using `samples/person.jpg`, `samples/animal.jpg`, and `samples/place.jpg` (`step_count=10`, `include_colour=False`).

Contact sheets:
- [contact_person.png](audit/contact_person.png)
- [contact_animal.png](audit/contact_animal.png)
- [contact_place.png](audit/contact_place.png)

---

## 1. Quantitative Acceptance Test Results (Section 9)

| Sample | Subject / Seg | Additivity Breaks (`step A -> B`, dropped) | Steps 1–3 (`strokes`, `max_verts`) | Max Step Ink Delta | Closed Lineart Strokes | Determinism |
| --- | --- | --- | --- | --- | --- | --- |
| `person.jpg` | `person` / `yolov8-seg` | `(7 -> 8, 31 dropped)` **FAIL** | `(1:0,0), (2:6,4), (3:7,4)` PASS | `22.7%` at Step 8 **FAIL** | `4` **FAIL** | PASS (`8.83s`) |
| `animal.jpg` | `animal` / `yolov8-seg` | `(7 -> 8, 12 dropped)` **FAIL** | `(1:0,0), (2:2,4), (3:3,4)` PASS | `16.7%` (but `-2.7%` at Step 8) **FAIL** | `1` **FAIL** | PASS (`4.84s`) |
| `place.jpg` | `place` / `full-frame-place` | `(7 -> 8, 12 dropped)` **FAIL** | `(3:4, 72 verts)` **FAIL** | `26.0%` at Step 2, `-21.8%` at Step 8 **FAIL** | `0` PASS | PASS (`8.73s`) |

---

## 2. Rule & Visual Violations by File and Function

### Violation 1: Steps do not only add — construction and tone are erased
- **Rule broken:** Section 1 ("Steps only add. Step `N+1` contains all strokes of step `N` unchanged") & Section 9 ("Overlaying step `N` on step `N+1` shows step `N` unchanged").
- **Where:** `services/api/pipeline/ladder.py` -> `build_ladder()` (lines 208–211):
  ```python
  if kind in ("lineart", "tone", "colour"):
      visible = list(line_selected)
  else:
      visible = list(cumulative)
  ```
  This drops 12–31 construction strokes at Step 8 (`lineart`). Additionally, when `include_colour=False`, Step 9 (`tone`) sets `fills=tone_all`, and Step 10 (`final_ink`) sets `fills=[]`, **erasing the shading** in the final step (visible in `contact_person.png` Steps 9 -> 10).

### Violation 2: Step 1 (Study) is a colour photo without bounding box or light arrow
- **Rule broken:** Section 3 & Section 7 (Step 1 Study: *"Grayscale reference with the subject's bounding box and light direction arrow"*).
- **Where:** `services/api/pipeline/render.py` -> `build_svg()` (lines 95–108) and `services/api/pipeline/runner.py` (lines 42–44). Currently renders the full-colour photo with a 3x3 grid and no bounding box or light-direction estimate.

### Violation 3: Landmarks are drawn as raw polygons instead of idealised Loomis construction
- **Rule broken:** Section 1 & Section 5 (*"Idealise before tracing. Landmarks decide where and how big a shape is. The shape drawn is a clean ellipse, box or wedge, never the raw detected points joined up"*).
- **Where:**
  - `services/api/pipeline/stages/masses.py` -> `_person_landmarks()` (lines 161–183): draws raw MediaPipe `left_eye`, `right_eye`, `lips_outer` polygons directly as Step 6 landmarks.
  - `services/api/pipeline/stages/lineart.py` -> `_face_organ_strokes()` (lines 135–155): re-draws the same raw MediaPipe polygons in Step 8 instead of clean curved strokes.
  - `services/api/pipeline/anatomy.py` -> `person_plan()` & `stages/masses.py` -> `_person_primary()`: does not draw the Loomis sphere with sliced sides, curved brow/nose/chin cross-contours, or jaw wedge.

### Violation 4: Early steps (Step 3 `place`) exceed vertex cap and trace outlines
- **Rule broken:** Section 9 (*"Steps 1 to 3: at most 12 strokes, no stroke over 30 vertices, no traced outline"*).
- **Where:** `services/api/pipeline/anatomy.py` -> `place_plan()` (lines 520–565) & `stages/guides.py` -> `_place_guides()`: `skyline` has 72 vertices at Step 3 (`contact_place.png` Step 3), which is a smoothed traced outline rather than 1–3 simple gesture lines.

### Violation 5: Tone is posterised flat polygons with no clipped hatching
- **Rule broken:** Section 6 & Section 7 (Step 8 Shadow shapes: 3–5 flat value regions; Step 9 Form shading: hatching/cross-hatching clipped to each value region; Step 10 Finish: lifted highlights + darkest 5% accents).
- **Where:** `services/api/pipeline/stages/tone.py` -> `build_tone()` (lines 35–95) & `ladder.py` (lines 162–166): only generates flat translucent polygons via percentile cuts and `dilate()`, with zero hatching strokes, zero highlight lifting, and no 3-step tone/shading/finish progression.

### Violation 6: Closed silhouette loops in `lineart` and `np.float32` coordinates
- **Rule broken:** Section 7 & Section 9 (*"Line art uses skeletonised open strokes, not closed mask outlines"*).
- **Where:** `services/api/pipeline/stages/lineart.py` -> `_silhouette_stroke()` (lines 79–110): emits closed `chaikin` loops (`closed=True`). Also `primitives.py` / `masses.py` store `np.float32` in `Stroke.points` instead of native Python `float`, breaking standard `json.dumps()`.

### Violation 7: Stroke model missing `step`, `kind`, `opacity`, and perspective/VP stage
- **Rule broken:** Section 4 & Section 7 (One shared `Stroke` list with `id`, `step`, `kind` in `guide | primitive | landmark | line | tone | accent`, `points`, `width`, `opacity`, `closed`; Step 5 Construction with cross-contours and RANSAC vanishing points).
- **Where:** `services/api/pipeline/context.py` (`Stroke` and `Step` dataclasses) and `services/api/pipeline/stages/` (no perspective/VP detector or Step 5 cross-contour generator).

### Violation 8: Missing sample types for Section 9 visual review
- **Where:** `samples/` currently has `person.jpg`, `animal.jpg`, `place.jpg`. Section 9 requires at least two photos per subject type, including a three-quarter portrait, two-point building, one-point corridor, and still life.
