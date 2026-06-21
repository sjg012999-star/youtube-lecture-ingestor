"""Orchestrate the slide-capture pipeline: source -> frames -> detector -> disk.

This is the Phase 0 entry point used by both the CLI and any future caller:

    result = capture_slides("https://youtu.be/...", "output/")
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import downloader, frame_sampler
from .hashing import hex_hash
from .models import CaptureResult, Slide
from .slide_detector import SlideDetector

logger = logging.getLogger(__name__)


@dataclass
class CaptureConfig:
    interval_sec: float = 1.0
    change_threshold: int = 10
    stable_distance: int = 4
    stability: int = 2
    hash_size: int = 8
    max_frame_width: int = 1280
    download_format: str = downloader.DEFAULT_FORMAT
    keep_video: bool = True


def capture_slides(
    source: str,
    output_dir: str,
    config: Optional[CaptureConfig] = None,
) -> CaptureResult:
    """Capture unique slides from ``source`` (a URL or a local video path).

    Writes slide PNGs and a ``manifest.json`` into ``output_dir`` and returns a
    :class:`CaptureResult`.
    """
    config = config or CaptureConfig()
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    # --- Resolve the source to a local video file -------------------------
    video_id: Optional[str] = None
    title: Optional[str] = None
    declared_duration: Optional[float] = None
    downloaded_path: Optional[Path] = None

    if downloader.is_url(source):
        logger.info("Downloading video: %s", source)
        dl = downloader.download_video(
            source, str(out / "video"), format_selector=config.download_format
        )
        video_path = dl.path
        downloaded_path = Path(dl.path)
        video_id, title, declared_duration = dl.video_id, dl.title, dl.duration_sec
    else:
        video_path = source
        if not Path(video_path).exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
        title = Path(video_path).stem

    info = frame_sampler.probe(video_path)
    duration = declared_duration or info.duration_sec
    logger.info(
        "Video ready: %s (%.0fs, %dx%d @ %.1ffps)",
        video_path, duration, info.width, info.height, info.fps,
    )

    # --- Stream frames through the detector -------------------------------
    detector = SlideDetector(
        change_threshold=config.change_threshold,
        stable_distance=config.stable_distance,
        stability=config.stability,
        hash_size=config.hash_size,
    )
    slides: list[Slide] = []

    for timestamp, frame_bgr in frame_sampler.sample_frames(
        video_path, interval_sec=config.interval_sec
    ):
        gray = frame_sampler.to_grayscale(frame_bgr)
        event = detector.process(timestamp, gray)
        if event is None:
            continue

        image = frame_sampler.resize_max_width(frame_bgr, config.max_frame_width)
        filename = f"slide_{event.index:03d}_{event.committed_at:.0f}s.png"
        image_path = out / filename
        frame_sampler.write_image(str(image_path), image)

        slides.append(
            Slide(
                index=event.index,
                appeared_at_sec=round(event.appeared_at, 3),
                captured_at_sec=round(event.committed_at, 3),
                image_path=filename,
                phash=hex_hash(event.phash, config.hash_size),
            )
        )
        logger.info("Slide %d captured at %.1fs -> %s", event.index, event.committed_at, filename)

    # --- Optionally drop the downloaded video -----------------------------
    if downloaded_path is not None and not config.keep_video and downloaded_path.exists():
        downloaded_path.unlink()
        video_path = str(downloaded_path)  # record original path even if removed

    result = CaptureResult(
        source=source,
        video_id=video_id,
        title=title,
        video_path=str(video_path),
        output_dir=str(out),
        duration_sec=round(duration, 3) if duration else None,
        params={
            "interval_sec": config.interval_sec,
            "change_threshold": config.change_threshold,
            "stable_distance": config.stable_distance,
            "stability": config.stability,
            "hash_size": config.hash_size,
            "max_frame_width": config.max_frame_width,
        },
        slides=slides,
    )

    manifest_path = out / "manifest.json"
    manifest_path.write_text(
        json.dumps(result.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logger.info("Captured %d slides -> %s", result.slide_count, manifest_path)

    return result
