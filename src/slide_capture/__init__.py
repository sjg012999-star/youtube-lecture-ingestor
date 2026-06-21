"""Slide capture core (Phase 0) for youtube-lecture-ingestor."""

from .capture import CaptureConfig, capture_slides
from .models import CaptureResult, Slide, SlideEvent
from .ocr import OCRResult, TesseractEngine, get_engine
from .slide_detector import SlideDetector
from .text_extraction import TextExtractionConfig, TextExtractionResult, extract_text
from .transcript import (
    TranscriptSegment,
    align_segments_to_slides,
    parse_srt,
    parse_vtt,
)
from .transcript_pipeline import TranscriptConfig, TranscriptResult, align_transcript
from .notes_pipeline import NotesConfig, NotesResult, generate_notes
from .summarizer import (
    ClaudeSummarizer,
    Summarizer,
    build_overview_prompt,
    build_slide_prompt,
    get_summarizer,
)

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
    # Phase 2 — transcript alignment
    "align_transcript",
    "TranscriptConfig",
    "TranscriptResult",
    "TranscriptSegment",
    "align_segments_to_slides",
    "parse_vtt",
    "parse_srt",
    # Phase 3 — LLM study notes
    "generate_notes",
    "NotesConfig",
    "NotesResult",
    "Summarizer",
    "ClaudeSummarizer",
    "get_summarizer",
    "build_slide_prompt",
    "build_overview_prompt",
]

__version__ = "0.1.0"
