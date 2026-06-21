"""Command-line interface for Phase 3 (LLM study notes).

    slide-notes output/
    slide-notes output/ --language Korean --effort max
    python -m slide_capture.notes_cli output/
"""

from __future__ import annotations

import argparse
import logging
import sys

from .notes_pipeline import NotesConfig, generate_notes


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="slide-notes",
        description="Summarise captured slides (OCR + transcript) into study notes with an LLM.",
    )
    p.add_argument(
        "output_dir",
        help="Output directory containing manifest.json (Phase 0/1/2 output)",
    )
    p.add_argument(
        "--model", default="claude-opus-4-8",
        help="Claude model id (default: claude-opus-4-8)",
    )
    p.add_argument(
        "--effort", default="high", choices=["low", "medium", "high", "max"],
        help="Thinking/effort level (default: high)",
    )
    p.add_argument(
        "--language", default="auto",
        help="Output language, e.g. English/Korean (default: auto = match source)",
    )
    p.add_argument(
        "--no-overview", action="store_true",
        help="Skip the lecture-level overview",
    )
    p.add_argument(
        "--no-files", action="store_true",
        help="Do not write notes.md",
    )
    p.add_argument("-q", "--quiet", action="store_true", help="Only log warnings/errors")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    config = NotesConfig(
        model=args.model,
        effort=args.effort,
        language=args.language,
        overview=not args.no_overview,
        write_files=not args.no_files,
    )

    try:
        result = generate_notes(args.output_dir, config)
    except (RuntimeError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Summarised {result.slides_with_notes}/{result.slide_count} slides "
        f"(overview={'yes' if result.has_overview else 'no'}, model={result.model}) "
        f"-> {result.output_dir}/notes.md"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
