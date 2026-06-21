"""Slide capture core (Phase 0) for youtube-lecture-ingestor."""

from .capture import CaptureConfig, capture_slides
from .models import CaptureResult, Slide, SlideEvent
from .ocr import OCRResult, TesseractEngine, get_engine
from .slide_detector import SlideDetector
from .text_extraction import TextExtractionConfig, TextExtractionResult, extract_text

__all__ = [
    # Phase 0 — slide capture
    "CaptureConfig",
    "capture_slides",
    "CaptureResult",
    "Slide",
    "SlideEvent",
    "SlideDetector",
    # Phase 1 — OCR text extraction
    "extract_text",
    "TextExtractionConfig",
    "TextExtractionResult",
    "OCRResult",
    "TesseractEngine",
    "get_engine",
]

__version__ = "0.1.0"
