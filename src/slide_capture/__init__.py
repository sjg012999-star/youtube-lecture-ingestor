"""Slide capture core (Phase 0) for youtube-lecture-ingestor."""

from .capture import CaptureConfig, capture_slides
from .models import CaptureResult, Slide, SlideEvent
from .slide_detector import SlideDetector

__all__ = [
    "CaptureConfig",
    "capture_slides",
    "CaptureResult",
    "Slide",
    "SlideEvent",
    "SlideDetector",
]

__version__ = "0.1.0"
