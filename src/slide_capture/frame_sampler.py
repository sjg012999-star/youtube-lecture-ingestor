"""Sample frames from a video file at a fixed time interval using OpenCV.

Kept separate from the detector so that the heavy/optional ``cv2`` dependency is
only imported when actually decoding video.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

import numpy as np


@dataclass
class VideoInfo:
    fps: float
    frame_count: int
    width: int
    height: int

    @property
    def duration_sec(self) -> float:
        if self.fps <= 0:
            return 0.0
        return self.frame_count / self.fps


def _import_cv2():
    try:
        import cv2  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - exercised only without cv2
        raise RuntimeError(
            "opencv-python is required for frame extraction. "
            "Install it with: pip install opencv-python"
        ) from exc
    return cv2


def probe(video_path: str) -> VideoInfo:
    """Read basic metadata without decoding the whole stream."""
    cv2 = _import_cv2()
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")
    try:
        return VideoInfo(
            fps=float(cap.get(cv2.CAP_PROP_FPS)) or 0.0,
            frame_count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        )
    finally:
        cap.release()


def sample_frames(
    video_path: str, interval_sec: float = 1.0
) -> Iterator[tuple[float, np.ndarray]]:
    """Yield ``(timestamp_sec, frame_bgr)`` roughly every ``interval_sec``.

    Uses ``grab()`` to skip undecoded frames cheaply and ``retrieve()`` only at
    sample points, so it stays fast on long lectures.
    """
    cv2 = _import_cv2()
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        if fps <= 0:
            fps = 30.0  # fall back when the container lacks an FPS tag
        step = max(1, int(round(fps * interval_sec)))

        frame_idx = 0
        next_sample = 0
        while True:
            grabbed = cap.grab()
            if not grabbed:
                break
            if frame_idx >= next_sample:
                ok, frame = cap.retrieve()
                if not ok:
                    break
                yield frame_idx / fps, frame
                next_sample += step
            frame_idx += 1
    finally:
        cap.release()


def to_grayscale(frame_bgr: np.ndarray) -> np.ndarray:
    cv2 = _import_cv2()
    return cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)


def resize_max_width(frame_bgr: np.ndarray, max_width: int) -> np.ndarray:
    """Downscale a frame so its width <= ``max_width`` (keeps aspect ratio)."""
    h, w = frame_bgr.shape[:2]
    if max_width <= 0 or w <= max_width:
        return frame_bgr
    cv2 = _import_cv2()
    scale = max_width / w
    return cv2.resize(
        frame_bgr, (max_width, int(round(h * scale))), interpolation=cv2.INTER_AREA
    )


def write_image(path: str, frame_bgr: np.ndarray) -> None:
    cv2 = _import_cv2()
    if not cv2.imwrite(path, frame_bgr):
        raise RuntimeError(f"Failed to write image: {path}")
