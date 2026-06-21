"""Phase 1 pipeline: OCR each captured slide and enrich the manifest.

Consumes the output of Phase 0 (a directory containing slide PNGs and
``manifest.json``), runs an OCR engine over every slide image, and:

* merges the recognised ``text`` (and confidence) into each slide entry of
  ``manifest.json``,
* writes a plain-text file per slide under ``<output_dir>/text/``,
* writes a combined ``transcript.txt`` of all slide text in order.

The OCR engine is injected, so the orchestration is testable without Tesseract.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .ocr import OCREngine, get_engine

logger = logging.getLogger(__name__)


@dataclass
class TextExtractionConfig:
    lang: str = "eng+kor"
    write_text_files: bool = True
    engine: str = "tesseract"


@dataclass
class SlideText:
    index: int
    image_path: str
    text: str
    char_count: int
    confidence: Optional[float]


@dataclass
class TextExtractionResult:
    output_dir: str
    lang: str
    engine: str
    slides: list[SlideText] = field(default_factory=list)

    @property
    def slide_count(self) -> int:
        return len(self.slides)

    @property
    def slides_with_text(self) -> int:
        return sum(1 for s in self.slides if s.text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_dir": self.output_dir,
            "lang": self.lang,
            "engine": self.engine,
            "slide_count": self.slide_count,
            "slides_with_text": self.slides_with_text,
            "slides": [asdict(s) for s in self.slides],
        }


def extract_text(
    output_dir: str,
    config: Optional[TextExtractionConfig] = None,
    engine: Optional[OCREngine] = None,
) -> TextExtractionResult:
    """Run OCR over the slides described by ``<output_dir>/manifest.json``.

    Args:
        output_dir: a Phase 0 output directory (must contain ``manifest.json``).
        config: extraction options (language, engine name, ...).
        engine: an explicit OCR engine; if omitted one is built from
            ``config.engine``. Injecting an engine keeps this testable.
    """
    config = config or TextExtractionConfig()
    engine = engine or get_engine(config.engine, **{})

    out = Path(output_dir)
    manifest_path = out / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"No manifest.json in {output_dir}. Run slide capture (Phase 0) first."
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    slide_entries = manifest.get("slides", [])

    text_dir = out / "text"
    if config.write_text_files:
        text_dir.mkdir(parents=True, exist_ok=True)

    results: list[SlideText] = []
    for entry in slide_entries:
        image_rel = entry["image_path"]
        image_path = out / image_rel
        if not image_path.exists():
            logger.warning("Slide image missing, skipping: %s", image_path)
            continue

        ocr = engine.image_to_text(str(image_path), config.lang)
        text = ocr.text or ""

        # Enrich the manifest entry in place.
        entry["text"] = text
        entry["ocr_confidence"] = ocr.confidence
        entry["ocr_lang"] = config.lang

        index = int(entry.get("index", len(results) + 1))
        if config.write_text_files:
            txt_name = Path(image_rel).with_suffix(".txt").name
            (text_dir / txt_name).write_text(text, encoding="utf-8")

        results.append(
            SlideText(
                index=index,
                image_path=image_rel,
                text=text,
                char_count=len(text),
                confidence=ocr.confidence,
            )
        )
        logger.info("Slide %d: %d chars (conf=%s)", index, len(text), ocr.confidence)

    # Persist enriched manifest and a combined transcript.
    manifest["ocr"] = {
        "engine": getattr(engine, "name", config.engine),
        "lang": config.lang,
        "slides_with_text": sum(1 for r in results if r.text),
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if config.write_text_files:
        transcript = "\n\n".join(
            f"[slide {r.index}] {r.text}".rstrip() for r in results if r.text
        )
        (out / "transcript.txt").write_text(transcript, encoding="utf-8")

    result = TextExtractionResult(
        output_dir=str(out),
        lang=config.lang,
        engine=getattr(engine, "name", config.engine),
        slides=results,
    )
    logger.info(
        "OCR complete: %d/%d slides had text", result.slides_with_text, result.slide_count
    )
    return result
