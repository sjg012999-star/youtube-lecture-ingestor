"""Phase 3 pipeline: summarise slides into structured study notes.

Reads a Phase 0/1/2 output directory (slides with OCR ``text`` and/or spoken
``transcript`` in ``manifest.json``) and uses an LLM to produce:

* a ``notes`` field per slide (concise study notes for that slide),
* a lecture-level overview synthesised from the per-slide notes,
* a readable ``notes.md`` combining everything.

The summariser is injected, so the orchestration is testable without any
network call or API key.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from .summarizer import (
    OVERVIEW_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    Summarizer,
    build_overview_prompt,
    build_slide_prompt,
    get_summarizer,
)

logger = logging.getLogger(__name__)


@dataclass
class NotesConfig:
    engine: str = "claude"
    model: str = "claude-opus-4-8"
    effort: str = "high"
    language: str = "auto"        # "auto" => match the source language
    write_files: bool = True
    overview: bool = True


@dataclass
class NotesResult:
    output_dir: str
    slides_with_notes: int
    slide_count: int
    has_overview: bool
    model: str
    metadata: dict[str, Any] = field(default_factory=dict)


def generate_notes(
    output_dir: str,
    config: Optional[NotesConfig] = None,
    summarizer: Optional[Summarizer] = None,
) -> NotesResult:
    """Summarise the slides in ``<output_dir>/manifest.json`` into study notes.

    Args:
        output_dir: an output directory containing ``manifest.json`` with slides
            that carry ``text`` (OCR, Phase 1) and/or ``transcript`` (Phase 2).
        config: summarisation options (engine, model, effort, language, ...).
        summarizer: an explicit engine; if omitted one is built from
            ``config``. Injecting a summariser keeps this testable offline.
    """
    config = config or NotesConfig()
    summarizer = summarizer or get_summarizer(
        config.engine, model=config.model, effort=config.effort
    )

    out = Path(output_dir)
    manifest_path = out / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"No manifest.json in {output_dir}. Run slide capture (Phase 0) first."
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    slides = manifest.get("slides", [])

    model_name = getattr(summarizer, "name", config.model)
    slide_notes: list[tuple[int, str]] = []
    slides_with_notes = 0

    for slide in slides:
        index = int(slide.get("index", len(slide_notes) + 1))
        ocr_text = slide.get("text", "") or ""
        transcript = slide.get("transcript", "") or ""
        if not ocr_text.strip() and not transcript.strip():
            slide["notes"] = ""
            logger.info("Slide %d: no source content, skipping", index)
            continue

        prompt = build_slide_prompt(
            index=index,
            ocr_text=ocr_text,
            transcript=transcript,
            language=config.language,
        )
        notes = summarizer.complete(prompt, system=SYSTEM_PROMPT).strip()
        slide["notes"] = notes
        if notes:
            slides_with_notes += 1
            slide_notes.append((index, notes))
        logger.info("Slide %d: %d chars of notes", index, len(notes))

    overview = ""
    if config.overview and slide_notes:
        overview = summarizer.complete(
            build_overview_prompt(slide_notes, config.language),
            system=OVERVIEW_SYSTEM_PROMPT,
        ).strip()

    manifest["notes"] = {
        "engine": config.engine,
        "model": model_name,
        "language": config.language,
        "slides_with_notes": slides_with_notes,
        "overview": overview,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if config.write_files:
        _write_notes_markdown(out, slides, overview)

    result = NotesResult(
        output_dir=str(out),
        slides_with_notes=slides_with_notes,
        slide_count=len(slides),
        has_overview=bool(overview),
        model=model_name,
        metadata=manifest["notes"],
    )
    logger.info(
        "Notes complete: %d/%d slides summarised (overview=%s)",
        slides_with_notes, len(slides), bool(overview),
    )
    return result


def _write_notes_markdown(out: Path, slides: list[dict], overview: str) -> None:
    lines: list[str] = ["# Lecture notes\n"]
    if overview:
        lines.append("## Overview\n")
        lines.append(overview + "\n")
    for slide in slides:
        notes = slide.get("notes")
        if not notes:
            continue
        idx = slide.get("index")
        ts = slide.get("captured_at_sec", slide.get("appeared_at_sec"))
        lines.append(f"## Slide {idx} ({ts}s)\n")
        lines.append(f"![slide {idx}]({slide.get('image_path', '')})\n")
        lines.append(notes + "\n")
    (out / "notes.md").write_text("\n".join(lines), encoding="utf-8")
