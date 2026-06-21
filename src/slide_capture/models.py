"""Data structures shared across the slide-capture pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class SlideEvent:
    """Emitted by :class:`SlideDetector` when a new, stable slide is committed.

    ``appeared_at`` is when the slide first showed up; ``committed_at`` is when
    it had been on screen long enough to be considered stable (and thus the
    moment whose frame is captured).
    """

    index: int
    appeared_at: float
    committed_at: float
    phash: int


@dataclass
class Slide:
    """A captured slide written to disk."""

    index: int
    appeared_at_sec: float
    captured_at_sec: float
    image_path: str
    phash: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CaptureResult:
    """Outcome of a full capture run, serialised into ``manifest.json``."""

    source: str
    video_id: Optional[str]
    title: Optional[str]
    video_path: str
    output_dir: str
    duration_sec: Optional[float]
    params: dict[str, Any]
    slides: list[Slide] = field(default_factory=list)

    @property
    def slide_count(self) -> int:
        return len(self.slides)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["slide_count"] = self.slide_count
        return data
