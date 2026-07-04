"""Data structures shared across the slide-capture pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class SlideEvent:
    """Emitted by :class:`SlideDetector` when a stable slide appearance commits.

    ``appeared_at`` is when the scene first showed up; ``committed_at`` is when
    it had been on screen long enough to be considered stable. ``is_new`` is
    False when the scene is a previously captured slide re-appearing (its
    ``index`` then refers to that existing slide).
    """

    index: int
    appeared_at: float
    committed_at: float
    phash: int
    is_new: bool = True
    # When the *previous* scene stopped matching the screen — i.e. the true end
    # of the outgoing slide's window. Earlier than ``appeared_at`` when a
    # transition animation sat in between.
    prev_scene_ended_at: Optional[float] = None


@dataclass
class Slide:
    """A captured slide written to disk.

    ``appearances`` lists every ``[start_sec, end_sec]`` window during which
    this slide was on screen — a slide the lecturer returns to has several.
    """

    index: int
    appeared_at_sec: float
    captured_at_sec: float
    image_path: str
    phash: str
    appearances: list[list[float]] = field(default_factory=list)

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
