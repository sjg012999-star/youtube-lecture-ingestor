"""Download a YouTube (or other yt-dlp-supported) video to a local file.

Phase 0 only needs the visual track, so the default format selector prefers a
single progressive MP4 (no separate audio stream to merge) which avoids needing
ffmpeg installed. Override ``format_selector`` for higher quality if ffmpeg is
available.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .net import ensure_ca_bundle

# Single-file progressive stream up to 720p; falls back to best available.
DEFAULT_FORMAT = "best[ext=mp4][height<=720]/best[height<=720]/best"

_URL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")


def is_url(source: str) -> bool:
    return bool(_URL_RE.match(source))


@dataclass
class DownloadResult:
    path: str
    video_id: Optional[str]
    title: Optional[str]
    duration_sec: Optional[float]


def download_video(
    url: str,
    output_dir: str,
    *,
    format_selector: str = DEFAULT_FORMAT,
    quiet: bool = False,
) -> DownloadResult:
    try:
        import yt_dlp  # noqa: PLC0415
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is required to download videos. Install it with: pip install yt-dlp"
        ) from exc

    ensure_ca_bundle()  # fix TLS verification on Pythons without a system CA bundle

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    ydl_opts = {
        "format": format_selector,
        "outtmpl": str(out / "%(id)s.%(ext)s"),
        "quiet": quiet,
        "no_warnings": quiet,
        "noprogress": quiet,
        # We only need pixels; skip extra network work where possible.
        "writethumbnail": False,
        "writesubtitles": False,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = ydl.prepare_filename(info)

    return DownloadResult(
        path=path,
        video_id=info.get("id"),
        title=info.get("title"),
        duration_sec=info.get("duration"),
    )
