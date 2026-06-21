"""Command-line interface for Phase 1 (OCR text extraction).

    slide-ocr output/ --lang eng+kor
    python -m slide_capture.ocr_cli output/ --lang eng
"""

from __future__ import annotations

import argparse
import logging
import sys

from .text_extraction import TextExtractionConfig, extract_text


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="slide-ocr",
        description="Extract text from captured slides (reads a Phase 0 output directory).",
    )
    p.add_argument(
        "output_dir",
        help="Phase 0 output directory containing manifest.json and slide images",
    )
    p.add_argument(
        "--lang", default="eng+kor",
        help="Tesseract language(s), e.g. 'eng', 'kor', 'eng+kor' (default: eng+kor)",
    )
    p.add_argument(
        "--engine", default="tesseract", choices=["tesseract"],
        help="OCR engine to use (default: tesseract)",
    )
    p.add_argument(
        "--no-text-files", action="store_true",
        help="Do not write per-slide .txt files or transcript.txt",
    )
    p.add_argument("-q", "--quiet", action="store_true", help="Only log warnings/errors")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    config = TextExtractionConfig(
        lang=args.lang,
        engine=args.engine,
        write_text_files=not args.no_text_files,
    )

    try:
        result = extract_text(args.output_dir, config)
    except (RuntimeError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        f"OCR done: {result.slides_with_text}/{result.slide_count} slides had text "
        f"-> {result.output_dir}/"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
