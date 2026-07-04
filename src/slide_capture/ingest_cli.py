"""One-shot pipeline: YouTube URL (or local video) -> study notes.

Runs all phases in order against one output directory:

    Phase 0  slide capture   (always)
    Phase 1  OCR             (skippable; degrades gracefully if Tesseract missing)
    Phase 2  transcript      (skippable; degrades gracefully if no subtitles)
    Phase 3  study notes     (skippable; needs ANTHROPIC_API_KEY)

    lecture-ingest "https://youtu.be/VIDEO_ID" -o output/
    python -m slide_capture.ingest_cli <url-or-file> -o output/

Phase 0 failure is fatal; later phases warn and continue so you always get the
most complete artefact the environment allows (notes work from OCR text alone,
or transcript alone).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

# Imported unqualified so tests can monkeypatch the stage functions.
from .capture import CaptureConfig, capture_slides
from .notes_pipeline import NotesConfig, generate_notes
from .text_extraction import TextExtractionConfig, extract_text
from .transcript_pipeline import TranscriptConfig, align_transcript

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lecture-ingest",
        description=(
            "Full pipeline: capture slides from a lecture video, OCR them, align "
            "the spoken transcript, and generate LLM study notes."
        ),
    )
    p.add_argument("source", help="YouTube/video URL or path to a local video file")
    p.add_argument(
        "-o", "--output", default="output", help="Output directory (default: ./output)"
    )
    # Phase 0
    p.add_argument(
        "--interval", type=float, default=1.0,
        help="Seconds between sampled frames (default: 1.0)",
    )
    p.add_argument(
        "--scene-threshold", type=float, default=0.40,
        help="Fraction of the frame that must change at once to count as "
             "a new slide (default: 0.40)",
    )
    # Phase 1
    p.add_argument(
        "--ocr-lang", default="eng+kor",
        help="Tesseract language(s) for OCR (default: eng+kor)",
    )
    p.add_argument("--skip-ocr", action="store_true", help="Skip OCR (Phase 1)")
    # Phase 2
    p.add_argument(
        "--sub-langs", default="en,ko",
        help="Subtitle language preference order (default: en,ko)",
    )
    p.add_argument(
        "--subtitle", help="Local .vtt/.srt file to use instead of downloading"
    )
    p.add_argument(
        "--skip-align", action="store_true", help="Skip transcript alignment (Phase 2)"
    )
    # Phase 3
    p.add_argument(
        "--notes-language", default="auto",
        help="Language for study notes; 'auto' matches the source (default: auto)",
    )
    p.add_argument(
        "--model", default=NotesConfig.model,
        help=f"Claude model for notes (default: {NotesConfig.model})",
    )
    p.add_argument("--skip-notes", action="store_true", help="Skip study notes (Phase 3)")
    p.add_argument("-q", "--quiet", action="store_true", help="Only log warnings/errors")
    return p


def run_pipeline(args: argparse.Namespace) -> int:
    """Execute the phases. Returns a process exit code."""
    # --- Phase 0: capture (fatal on failure) -------------------------------
    print(f"[1/4] Capturing slides from {args.source} ...")
    capture = capture_slides(
        args.source,
        args.output,
        CaptureConfig(
            interval_sec=args.interval, scene_threshold=args.scene_threshold
        ),
    )
    print(f"      {capture.slide_count} slides -> {args.output}/")
    if capture.slide_count == 0:
        print("No slides detected; nothing further to do.", file=sys.stderr)
        return 1

    # --- Phase 1: OCR (best effort) ----------------------------------------
    if args.skip_ocr:
        print("[2/4] OCR skipped (--skip-ocr)")
    else:
        print("[2/4] Extracting slide text (OCR) ...")
        try:
            ocr = extract_text(args.output, TextExtractionConfig(lang=args.ocr_lang))
            print(f"      {ocr.slides_with_text}/{ocr.slide_count} slides had text")
        except RuntimeError as exc:
            print(f"      warning: OCR unavailable, continuing without it ({exc})",
                  file=sys.stderr)

    # --- Phase 2: transcript alignment (best effort) ------------------------
    if args.skip_align:
        print("[3/4] Transcript alignment skipped (--skip-align)")
    else:
        print("[3/4] Aligning spoken transcript ...")
        try:
            aligned = align_transcript(
                args.output,
                TranscriptConfig(subtitle_path=args.subtitle, langs=args.sub_langs),
            )
            print(
                f"      {aligned.segment_count} segments -> "
                f"{aligned.slides_with_transcript}/{aligned.slide_count} slides"
            )
        except RuntimeError as exc:
            print(f"      warning: no transcript, continuing without it ({exc})",
                  file=sys.stderr)

    # --- Phase 3: study notes (needs an API key) ----------------------------
    if args.skip_notes:
        print("[4/4] Study notes skipped (--skip-notes)")
    elif not os.environ.get("ANTHROPIC_API_KEY"):
        print(
            "[4/4] Study notes skipped: ANTHROPIC_API_KEY is not set.\n"
            f"      Set it and run: slide-notes {args.output}/",
            file=sys.stderr,
        )
    else:
        print("[4/4] Generating study notes ...")
        notes = generate_notes(
            args.output,
            NotesConfig(model=args.model, language=args.notes_language),
        )
        print(f"      {notes.slides_with_notes}/{notes.slide_count} slides summarised")

    print(f"\nDone. See {args.output}/manifest.json, aligned.md, notes.md")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(message)s",
    )
    try:
        return run_pipeline(args)
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
