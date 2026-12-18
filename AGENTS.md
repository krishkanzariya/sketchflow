# SketchHelper / SketchFlow Agent Rules

Full specification: `docs/DRAWING_SPEC.md` (read in full before modifying `services/api/pipeline`).

## Governing Rule

Every step the app shows must be something a hand can do with a pencil. A filtered photo, a raw edge map, or an AI-restyled image is never a drawing step.

## Four Core Rules

1. **Steps only add.** Step `N+1` contains all strokes of step `N` unchanged (never redraw, move, or erase earlier strokes).
2. **Early steps are simple and measured.** Steps 1–3 use only straight lines, ovals, and simple closed shapes, never traced outlines.
3. **Every line is drawable by a beginner in under a minute.**
4. **Each step has a one-sentence instruction in plain words** generated from measured facts.

## Stroke Model & Hard Constraints

- **One shared stroke list:** every stroke has `id`, `step`, `kind` (`guide`, `primitive`, `landmark`, `line`, `tone`, `accent`), `points`, `width`, `opacity`, `closed`.
- **Line art:** skeletonised open strokes, not closed mask outlines.
- **Landmarks:** used only to place and size idealised primitives (Loomis sphere/jaw/brow/nose/chin), never drawn as raw landmark polygons.
- **Tone:** 3 to 5 flat value regions, then hatching clipped to each region.
- **Deterministic:** identical input + options must produce identical stroke lists.
