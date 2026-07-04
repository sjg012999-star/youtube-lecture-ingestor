"""Phase 2 pipeline: fetch subtitles, align them to slides, enrich the manifest.

Reads a Phase 0/1 output directory and attaches the *spoken* transcript to each
slide based on timing:

* subtitles come from an explicit file (``--subtitle``), an injected fetcher, or
  yt-dlp using the manifest's source URL,
* each slide entry gains a ``transcript`` field (what was said while that slide
  was on screen),
* an ``aligned.md`` is written combining each slide's OCR text and transcript.

The fetch step is injectable so the orchestration is testable offline.
"""

from __future__ import annotations

import glob
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from .downloader import is_url
from .net import ensure_ca_bundle
from .transcript import (
    TranscriptSegment,
    align_segments_to_slides,
    format_transcript,
    parse_subtitle_file,
)

logger = logging.getLogger(__name__)

SubtitleFetcher = Callable[[], list[TranscriptSegment]]


@dataclass
class TranscriptConfig:
    subtitle_path: Optional[str] = None
    langs: str = "en,ko"          # comma-separated preference order
    use_auto_captions: bool = True
    write_files: bool = True
    time_key: str = "appeared_at_sec"


@dataclass
class TranscriptResult:
    output_dir: str
    segment_count: int
    slides_with_transcript: int
    slide_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


def fetch_subtitles(
    url: str, output_dir: str, *, langs: list[str], use_auto: bool = True
) -> Optional[list[TranscriptSegment]]:
    """Download subtitles via yt-dlp and parse the best matching language."""
    try:
        import yt_dlp  # noqa: PLC0415
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is required to fetch subtitles. Install with: pip install yt-dlp"
        ) from exc

    ensure_ca_bundle()  # fix TLS verification on Pythons without a system CA bundle

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    ydl_opts = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": use_auto,
        "subtitleslangs": langs,
        "subtitlesformat": "vtt",
        "outtmpl": str(out / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.extract_info(url, download=True)

    # Pick the first vtt matching language preference order, else any vtt.
    vtts = glob.glob(str(out / "*.vtt"))
    if not vtts:
        return None
    chosen = vtts[0]
    for lang in langs:
        match = [v for v in vtts if f".{lang}." in Path(v).name]
        if match:
            chosen = match[0]
            break
    logger.info("Using subtitle file: %s", chosen)
    return parse_subtitle_file(chosen)


def align_transcript(
    output_dir: str,
    config: Optional[TranscriptConfig] = None,
    segments: Optional[list[TranscriptSegment]] = None,
    fetcher: Optional[SubtitleFetcher] = None,
) -> TranscriptResult:
    """Align a transcript to the slides described by ``<output_dir>/manifest.json``.

    Resolution order for the transcript: ``segments`` arg, then
    ``config.subtitle_path``, then ``fetcher``, then yt-dlp via the manifest's
    source URL.
    """
    config = config or TranscriptConfig()
    out = Path(output_dir)
    manifest_path = out / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"No manifest.json in {output_dir}. Run slide capture (Phase 0) first."
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    slides = manifest.get("slides", [])

    if segments is None:
        segments = _resolve_segments(manifest, out, config, fetcher)

    aligned = align_segments_to_slides(slides, segments, config.time_key)

    slides_with_text = 0
    for slide in slides:
        text = format_transcript(aligned.get(int(slide["index"]), []))
        slide["transcript"] = text
        if text:
            slides_with_text += 1

    manifest["transcript"] = {
        "segment_count": len(segments),
        "slides_with_transcript": slides_with_text,
        "langs": config.langs,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if config.write_files:
        _write_aligned_markdown(out, slides)

    result = TranscriptResult(
        output_dir=str(out),
        segment_count=len(segments),
        slides_with_transcript=slides_with_text,
        slide_count=len(slides),
        metadata=manifest["transcript"],
    )
    logger.info(
        "Aligned %d segments -> %d/%d slides have transcript",
        len(segments), slides_with_text, len(slides),
    )
    return result


def _resolve_segments(manifest, out, config, fetcher) -> list[TranscriptSegment]:
    if config.subtitle_path:
        return parse_subtitle_file(config.subtitle_path)
    if fetcher is not None:
        return fetcher()
    source = manifest.get("source")
    if not source or not is_url(source):
        raise RuntimeError(
            "No transcript source. Provide --subtitle FILE, or run on a manifest "
            "whose source is a URL so subtitles can be downloaded."
        )
    langs = [lang.strip() for lang in config.langs.split(",") if lang.strip()]
    segments = fetch_subtitles(
        source, str(out / "subs"), langs=langs, use_auto=config.use_auto_captions
    )
    if segments is None:
        raise RuntimeError(f"No subtitles available for {source}")
    return segments


def _write_aligned_markdown(out: Path, slides: list[dict]) -> None:
    lines: list[str] = ["# Aligned lecture\n"]
    for slide in slides:
        idx = slide.get("index")
        ts = slide.get("captured_at_sec", slide.get("appeared_at_sec"))
        lines.append(f"## Slide {idx} ({ts}s)\n")
        lines.append(f"![slide {idx}]({slide.get('image_path', '')})\n")
        if slide.get("text"):
            lines.append(f"**On slide (OCR):**\n\n{slide['text']}\n")
        if slide.get("transcript"):
            lines.append(f"**Spoken:**\n\n{slide['transcript']}\n")
    (out / "aligned.md").write_text("\n".join(lines), encoding="utf-8")
