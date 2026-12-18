#!/usr/bin/env python3
"""CLI runner for SketchFlow: generate step-by-step drawing images from an input photo."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "services" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate step-by-step drawing images with SketchFlow.")
    parser.add_argument("input", type=Path, help="Path to input image (JPG/PNG/WebP)")
    parser.add_argument("-o", "--output", type=Path, default=Path("out_steps"), help="Output directory")
    parser.add_argument("--steps", type=int, choices=[6, 10, 14], default=10, help="Number of steps (6, 10, 14)")
    parser.add_argument("--style", choices=["pencil", "ink"], default="pencil", help="Drawing style")
    parser.add_argument(
        "--subject",
        choices=["auto", "person", "animal", "place", "generic"],
        default="auto",
        help="Subject type override",
    )
    parser.add_argument("--no-colour", action="store_true", help="Omit flat colour pass")
    parser.add_argument("--fit-threshold", type=float, default=None, help="Primitive fit IoU threshold (0.0 - 1.0)")
    parser.add_argument("--gif", action="store_true", help="Also export animated timelapse.gif")
    args = parser.parse_args()

    if args.fit_threshold is not None:
        os.environ["SKETCHHELPER_PRIMITIVE_FIT_THRESHOLD"] = str(args.fit_threshold)

    from export import build_gif
    from pipeline.preprocess import decode_image
    from pipeline.runner import run_pipeline

    if not args.input.exists():
        print(f"Input file not found: {args.input}", file=sys.stderr)
        return 1

    image = decode_image(args.input.read_bytes())
    context, steps = run_pipeline(
        image,
        args.output,
        subject_type=args.subject,
        style=args.style,
        include_colour=not args.no_colour,
        step_count=args.steps,
    )
    print(f"Subject: {context.subject_type} (segmentation={context.meta.get('segmentation')})")
    print(f"Generated {len(steps)} steps in {args.output}")

    if args.gif:
        public_steps = [
            {"svgUrl": f"/files/{s['svgFile']}", "pngUrl": f"/files/{s['pngFile']}"}
            for s in steps
        ]
        gif_path = args.output / "timelapse.gif"
        gif_path.write_bytes(build_gif(args.output, public_steps))
        print(f"Exported {gif_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
