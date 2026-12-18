# Third-party licences and attribution

This project has not chosen a licence for its own source code yet. The
components below keep their upstream licences. Before distributing a build,
verify the exact resolved versions with:

```bash
cd services/api && .venv/bin/pip install pip-licenses && .venv/bin/pip-licenses
cd apps/web && npx license-checker --summary
```

## Python runtime

| Package | Licence | Notes |
| --- | --- | --- |
| Python 3.12 | PSF-2.0 | Interpreter |
| FastAPI | MIT | Web framework |
| Uvicorn | BSD-3-Clause | ASGI server |
| python-multipart | Apache-2.0 | Multipart uploads |
| NumPy | BSD-3-Clause | Array math |
| OpenCV (`opencv-python-headless`) | Apache-2.0 | OpenCV itself; wheel packaging has its own notices |
| Pillow | HPND | PIL-derived permissive licence |
| scikit-image | BSD-3-Clause | Image utilities |
| scikit-learn | BSD-3-Clause | k-means quantisation |
| SciPy | BSD-3-Clause | Numerical support |
| CairoSVG | LGPL-3.0-or-later | Dynamically used; Cairo/Pango are system libraries with their own LGPL/MPL terms |
| pypdf | BSD-3-Clause | PDF assembly |
| pytest | MIT | Test runner |
| httpx | BSD-3-Clause | Test client transport |

`cairosvg` needs the system Cairo/Pango libraries installed (for example
`libcairo2` and `libpango-1.0-0` on Debian/Ubuntu). Those libraries are not
vendored into this repository.

## Optional / not bundled

| Component | Licence | Notes |
| --- | --- | --- |
| `rembg` | MIT | Optional segmentation backend, installed by the operator |
| U²-Net / U²-NetP weights | Apache-2.0 (upstream U²-Net) | Downloaded by `rembg` on first use; not committed here |
| MediaPipe (Phase 3) | Apache-2.0 | Planned, not currently a dependency |
| ONNX Runtime (Phase 3/6) | MIT | Planned, not a dependency |

No model weights or binaries are included in this repository. If you enable
`rembg`, review the model download and its licence for your deployment.

## JavaScript / TypeScript

| Package | Licence |
| --- | --- |
| React, React DOM | MIT |
| Zustand | MIT |
| Vite | MIT |
| `@vitejs/plugin-react` | MIT |
| TypeScript | Apache-2.0 |
| Tailwind CSS | MIT |
| PostCSS, Autoprefixer | MIT |
| `vite-plugin-pwa`, Workbox | MIT |
| Vitest | MIT |
| `@types/*` packages | MIT |

Generated service-worker code comes from Workbox (MIT) via `vite-plugin-pwa`.

## Sample photos

All three files in `samples/` are dedicated to the public domain under
**CC0 1.0**. Attribution is provided as a courtesy; see
[`samples/ATTRIBUTION.md`](../samples/ATTRIBUTION.md) for creators and source
links.

## Fonts

The UI uses operating-system font stacks only (Iowan Old Style / Palatino /
Georgia and the platform sans-serif). No web fonts are redistributed.

## Icons and artwork

The SketchHelper brand mark, UI icons and generated PWA icons are original
SVG/PNG assets created for this repository.
