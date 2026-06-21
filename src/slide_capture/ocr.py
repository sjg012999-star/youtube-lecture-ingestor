"""OCR engine abstraction for extracting text from slide images.

The engine is a small interface so the Phase 1 pipeline can be unit-tested with
a fake engine (no Tesseract / Pillow required), and so alternative backends
(EasyOCR, cloud OCR, ...) can be added later without touching the pipeline.

Default backend: Tesseract via ``pytesseract``. It needs the system
``tesseract`` binary plus language data, e.g. on macOS:

    brew install tesseract tesseract-lang
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol, runtime_checkable


@dataclass
class OCRResult:
    text: str
    confidence: Optional[float]  # mean per-word confidence in 0..100, if known


@runtime_checkable
class OCREngine(Protocol):
    def image_to_text(self, image_path: str, lang: str) -> OCRResult: ...


class TesseractEngine:
    """OCR backend backed by Tesseract.

    Args:
        grayscale: convert to grayscale before OCR (often steadier on slides).
    """

    name = "tesseract"

    def __init__(self, *, grayscale: bool = True) -> None:
        self.grayscale = grayscale

    def image_to_text(self, image_path: str, lang: str) -> OCRResult:
        pytesseract, Image = self._import()
        image = Image.open(image_path)
        if self.grayscale:
            image = image.convert("L")

        text = pytesseract.image_to_string(image, lang=lang).strip()
        confidence = self._mean_confidence(pytesseract, image, lang)
        return OCRResult(text=text, confidence=confidence)

    @staticmethod
    def _mean_confidence(pytesseract, image, lang) -> Optional[float]:
        try:
            data = pytesseract.image_to_data(
                image, lang=lang, output_type=pytesseract.Output.DICT
            )
        except Exception:  # pragma: no cover - confidence is best-effort
            return None
        confs = [float(c) for c in data.get("conf", []) if str(c) not in ("-1", "")]
        if not confs:
            return None
        return round(sum(confs) / len(confs), 2)

    @staticmethod
    def _import():
        try:
            import pytesseract  # noqa: PLC0415
            from PIL import Image  # noqa: PLC0415
        except ImportError as exc:
            raise RuntimeError(
                "Tesseract OCR requires pytesseract and Pillow. Install with:\n"
                "  pip install pytesseract pillow\n"
                "and the system binary, e.g.: brew install tesseract tesseract-lang"
            ) from exc
        return pytesseract, Image


def get_engine(name: str = "tesseract", **kwargs) -> OCREngine:
    """Factory for OCR engines by name."""
    if name == "tesseract":
        return TesseractEngine(**kwargs)
    raise ValueError(f"Unknown OCR engine: {name!r}")
