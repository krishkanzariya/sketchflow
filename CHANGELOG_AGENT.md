# Agent Change Log

Running log of changes made during Stage 2 of completing SketchFlow.

| File | Change | Why |
| --- | --- | --- |
| `services/api/pipeline/primitives.py` | **Added** geometric primitive fitter (`fit_best_primitive`, `extract_straight_lines`, `primitive_to_stroke`). | Fits circles, ellipses, rotated rectangles, triangles, and simplified polygons to each object mask by highest IoU, plus major/minor PCA axes and straight lines, replacing wobbly splines in early steps. |
| `services/api/pipeline/segment.py` | **Updated** `segment()` and added `_extract_object_masks()`. | Recovers multiple separated foreground objects in `context.meta["object_masks"]` instead of keeping only a single GrabCut blob. |
| `services/api/pipeline/stages/guides.py` | **Updated** `_open()` and `build_guides()`. | Uses non-smoothed straight construction lines (`smooth=False`) and emits per-object bounding boxes and PCA axes for multi-object/generic scenes. |
| `services/api/pipeline/stages/masses.py` | **Updated** `_oval()`, `_person_primary()`, `_generic_masses()`, `build_masses()`, `build_structure()`. | Uses fitted geometric primitives for primary masses, clean geometric torso trapezoid for portraits, and non-wobbly simplified polygons for secondary masses. |
| `services/api/pipeline/stages/lineart.py` | **Updated** `_silhouette_stroke()` and replaced `_contour_strokes()` with `_skeleton_strokes()`. | Uses `skimage.morphology.skeletonize` + existing `skeleton.trace_skeleton()` + open `cv2.approxPolyDP` to produce clean open strokes instead of double-walled closed loops. |
| `services/api/config.py` & `services/api/.env.example` | **Updated** with `PRIMITIVE_FIT_THRESHOLD` (`SKETCHHELPER_PRIMITIVE_FIT_THRESHOLD`). | Makes the primitive-fitting IoU threshold configurable via environment variable. |
| `.gitignore` | **Updated** to ignore `index.pdf`, `detail.pdf`, model weights, and stray `step_*.png`/`step_*.svg`. | Ensures personal college PDFs, weights, and generated outputs are never committed. |
| `scripts/run_sketchflow.py` | **Added** CLI runner (`--steps`, `--style`, `--subject`, `--no-colour`, `--fit-threshold`, `--gif`). | Enables running the pipeline directly from the command line on any image. |
| `services/api/pipeline/landmarks_mp.py` | **Added** MediaPipe FaceLandmarker (478 pts) and PoseLandmarker (33 pts) wrapper. | Replaces Haar/ratio guesses with real detected facial organs (eyes, eyebrows, nose, lips) and body joints. |
| `services/api/pipeline/classify.py` | **Updated** `classify()` to use `yolov8-seg` `object_classes` and accept `yolov8-seg`/`rembg` masks. | Accurately classifies people and animals detected by YOLOv8-seg. |
| `services/api/requirements.txt` | **Updated** with `mediapipe==1.4.0` and `ultralytics==8.4.246`. | Pins the newly added ML segmentation and landmark packages. |
| `services/api/pipeline/render.py` | **Updated** stroke colours, opacities, and width factors for `pencil` vs `ink`. | Makes `pencil` soft graphite (`0.80` opacity, lighter weight) and `ink` bold jet-black (`1.0` opacity, stronger line-weight contrast). |
| `services/api/pipeline/stages/tone.py` | **Updated** `build_tone()` opacity contrast for `ink` vs `pencil`. | Gives `ink` sharper dark shadow washes while keeping `pencil` soft. |
| `services/api/tests/test_primitives.py` | **Added** unit and integration tests for primitive fitting, multi-object segmentation, and 5 varied image types. | Verifies circle/rectangle/triangle fitting, multi-object separation, non-wobbly early steps, and open-stroke skeletonized lineart. |
