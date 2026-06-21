"""Command-line interface for Phase 2 (transcript alignment).

    slide-align output/ --langs en,ko
    slide-align output/ --subtitle lecture.en.vtt
    python -m slide_capture.transcript_cli output/
"""

from __future__ import annotations

import argparse
import logging
import sys

from .transcript_pipeline import TranscriptConfig, align_transcript


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="slide-align",
        description="Align a spoken transcript to captured slides by timestamp.",
    )
    p.add_argument(
        "output_dir",
        help="Phase 0 output directory containing manifest.json",
    )
    p.add_argument(
        "--subtitle",
        help="Path to a local .vtt/.srt subtitle file (skips downloading)",
    )
    p.add_argument(
        "--langs", default="en,ko",
        help="Subtitle language preference order, comma-separated (default: en,ko)",
    )
    p.add_argument(
        "--no-auto-captions", action="store_true",
        help="Do not fall back to YouTube auto-generated captions",
    )
    p.add_argument(
        "--no-files", action="store_true",
        help="Do not write aligned.md",
    )
    p.add_argument("-q", "--quiet", action="store_true", help="Only log warnings/errors")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    config = TranscriptConfig(
        subtitle_path=args.subtitle,
        langs=args.langs,
        use_auto_captions=not args.no_auto_captions,
        write_files=not args.no_files,
    )

    try:
        result = align_transcript(args.output_dir, config)
    except (RuntimeError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Aligned {result.segment_count} segments -> "
        f"{result.slides_with_transcript}/{result.slide_count} slides "
        f"have transcript ({result.output_dir}/)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
