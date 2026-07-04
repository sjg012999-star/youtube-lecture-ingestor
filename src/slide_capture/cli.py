"""Command-line interface for the slide capture core.

    slide-capture <url-or-file> -o output/ --interval 1.0
    python -m slide_capture <url-or-file> -o output/
"""

from __future__ import annotations

import argparse
import logging
import sys

from .capture import CaptureConfig, capture_slides


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="slide-capture",
        description="Capture unique lecture slides from a YouTube URL or local video file.",
    )
    p.add_argument("source", help="YouTube/video URL or path to a local video file")
    p.add_argument(
        "-o", "--output", default="output", help="Output directory (default: ./output)"
    )
    p.add_argument(
        "--interval", type=float, default=1.0,
        help="Seconds between sampled frames (default: 1.0)",
    )
    p.add_argument(
        "--scene-threshold", type=float, default=0.40,
        help="Fraction of the frame that must change at once to count as "
             "a new slide (default: 0.40)",
    )
    p.add_argument(
        "--dup-threshold", type=float, default=0.05,
        help="Below this fraction of difference vs. an earlier slide, the "
             "scene is that slide re-appearing, not a new one (default: 0.05)",
    )
    p.add_argument(
        "--stability", type=int, default=2,
        help="Consecutive stable samples required before capture (default: 2)",
    )
    p.add_argument(
        "--max-width", type=int, default=1280,
        help="Downscale saved slides to at most this width, 0 to disable (default: 1280)",
    )
    p.add_argument(
        "--discard-video", action="store_true",
        help="Delete the downloaded video after capture",
    )
    p.add_argument("-q", "--quiet", action="store_true", help="Only log warnings/errors")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    config = CaptureConfig(
        interval_sec=args.interval,
        scene_threshold=args.scene_threshold,
        dup_threshold=args.dup_threshold,
        stability=args.stability,
        max_frame_width=args.max_width,
        keep_video=not args.discard_video,
    )

    try:
        result = capture_slides(args.source, args.output, config)
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Captured {result.slide_count} slides into {result.output_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
