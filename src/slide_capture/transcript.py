"""Subtitle parsing and slide alignment (pure, dependency-free).

Parses WebVTT / SRT subtitle text into timed segments and aligns those segments
to slides by their timestamps. All functions here are pure so they can be
unit-tested without any network or external tools.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_TS_RE = re.compile(r"(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}")
_TAG_RE = re.compile(r"<[^>]+>")  # strip <c>, <00:00:01.000>, etc.


@dataclass
class TranscriptSegment:
    start: float  # seconds
    end: float    # seconds
    text: str


def parse_timestamp(ts: str) -> float:
    """Parse 'HH:MM:SS.mmm' / 'MM:SS.mmm' / SRT 'HH:MM:SS,mmm' into seconds."""
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        h, m, s = parts
    elif len(parts) == 2:
        h, m, s = "0", parts[0], parts[1]
    else:
        raise ValueError(f"Unrecognised timestamp: {ts!r}")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _clean(text: str) -> str:
    text = _TAG_RE.sub("", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&")
    return " ".join(text.split())


_OVERLAP_WINDOW = 40  # words of tail context to check for overlap


def _dedupe(segments: list[TranscriptSegment]) -> list[TranscriptSegment]:
    """Collapse the rolling-window duplication of YouTube auto-captions.

    Auto-generated captions repeat the previous line at the head of each cue
    (``[old line]\\n[new line]``) and emit short "clearing" cues that just repeat
    the current line. Naive concatenation yields each phrase 2-3x. We de-dupe by
    word-level overlap merge: for each cue, strip the longest prefix that already
    matches the tail of what we've emitted, and keep only the genuinely new
    words. A fully-overlapping cue is dropped, extending the previous segment's
    end time so slide alignment still covers the full span.
    """
    out: list[TranscriptSegment] = []
    recent: list[str] = []  # bounded tail of already-emitted words
    for seg in segments:
        words = seg.text.split()
        if not words:
            continue
        overlap = 0
        for k in range(min(len(recent), len(words)), 0, -1):
            if recent[-k:] == words[:k]:
                overlap = k
                break
        new_words = words[overlap:]
        if not new_words:
            # Fully redundant cue — keep its timing on the previous segment.
            if out and seg.end > out[-1].end:
                out[-1] = TranscriptSegment(out[-1].start, seg.end, out[-1].text)
            continue
        out.append(TranscriptSegment(seg.start, seg.end, " ".join(new_words)))
        recent.extend(new_words)
        del recent[:-_OVERLAP_WINDOW]
    return out


def parse_vtt(content: str) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    for block in re.split(r"\r?\n\s*\r?\n", content.strip()):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if ts_idx is None:
            continue  # WEBVTT header, NOTE, STYLE, ...
        m = re.match(r"\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", lines[ts_idx])
        if not m:
            continue
        start, end = parse_timestamp(m.group(1)), parse_timestamp(m.group(2))
        text = _clean(" ".join(lines[ts_idx + 1:]))
        if text:
            segments.append(TranscriptSegment(start, end, text))
    return _dedupe(segments)


def parse_srt(content: str) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    for block in re.split(r"\r?\n\s*\r?\n", content.strip()):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if ts_idx is None:
            continue
        m = re.match(r"\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", lines[ts_idx])
        if not m:
            continue
        start, end = parse_timestamp(m.group(1)), parse_timestamp(m.group(2))
        text = _clean(" ".join(lines[ts_idx + 1:]))
        if text:
            segments.append(TranscriptSegment(start, end, text))
    return _dedupe(segments)


def parse_subtitle_file(path: str) -> list[TranscriptSegment]:
    content = Path(path).read_text(encoding="utf-8", errors="replace")
    if path.lower().endswith(".srt"):
        return parse_srt(content)
    return parse_vtt(content)  # default/.vtt


def slide_windows(
    slides: list[dict], time_key: str = "appeared_at_sec"
) -> list[tuple[int, float, float]]:
    """Return ``(index, start_sec, end_sec)`` windows in chronological order.

    A slide with an ``appearances`` list (it re-appeared later in the lecture)
    contributes one window per appearance, so speech from every showing is
    attributed to the same slide. Each window owns the time from its start
    until the next window starts (the last runs to +inf), so transition
    moments are covered too. Slides without ``appearances`` fall back to their
    single appearance timestamp.
    """

    def start_of(s: dict) -> float:
        return float(s.get(time_key, s.get("captured_at_sec", 0.0)) or 0.0)

    starts: list[tuple[float, int]] = []
    for s in slides:
        idx = int(s["index"])
        apps = s.get("appearances") or []
        if apps:
            starts.extend((float(a[0]), idx) for a in apps)
        else:
            starts.append((start_of(s), idx))
    starts.sort()

    windows: list[tuple[int, float, float]] = []
    for i, (start, idx) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else float("inf")
        windows.append((idx, start, end))
    return windows


def align_segments_to_slides(
    slides: list[dict],
    segments: list[TranscriptSegment],
    time_key: str = "appeared_at_sec",
) -> dict[int, list[TranscriptSegment]]:
    """Map each transcript segment to the slide whose time window contains its
    start. Segments before the first slide appears are attached to slide one."""
    windows = slide_windows(slides, time_key)
    result: dict[int, list[TranscriptSegment]] = {idx: [] for idx, _, _ in windows}
    if not windows:
        return result

    for seg in segments:
        t = seg.start
        for idx, start, end in windows:
            if start <= t < end:
                result[idx].append(seg)
                break
        else:
            if t < windows[0][1]:  # spoken before the first slide
                result[windows[0][0]].append(seg)
    return result


def join_segments(segments: list[TranscriptSegment]) -> str:
    return " ".join(seg.text for seg in segments).strip()


def format_transcript(
    segments: list[TranscriptSegment],
    *,
    pause_sec: float = 3.0,
    max_paragraph_chars: int = 700,
) -> str:
    """Render a slide's segments as readable lecture-note paragraphs.

    A paragraph breaks where the lecturer pauses (gap between segments longer
    than ``pause_sec`` — which also covers time spent on other slides for a
    slide that re-appears), or when a paragraph grows past
    ``max_paragraph_chars`` so a long uninterrupted stretch stays readable.
    """
    paragraphs: list[str] = []
    current: list[str] = []
    current_len = 0
    prev_end: Optional[float] = None

    for seg in sorted(segments, key=lambda s: s.start):
        gap = (seg.start - prev_end) if prev_end is not None else 0.0
        if current and (gap > pause_sec or current_len >= max_paragraph_chars):
            paragraphs.append(" ".join(current))
            current, current_len = [], 0
        current.append(seg.text)
        current_len += len(seg.text) + 1
        prev_end = seg.end
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(paragraphs).strip()
