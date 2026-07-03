"""Orchestration tests for the one-shot `lecture-ingest` pipeline.

Stage functions are monkeypatched so no video, OCR, network, or API key is
needed — these tests pin the wiring: order, graceful degradation, skip flags.
"""

from dataclasses import dataclass, field

import pytest

from slide_capture import ingest_cli


@dataclass
class FakeCapture:
    slide_count: int = 3


@dataclass
class FakeOCR:
    slides_with_text: int = 2
    slide_count: int = 3


@dataclass
class FakeAligned:
    segment_count: int = 10
    slides_with_transcript: int = 3
    slide_count: int = 3


@dataclass
class FakeNotes:
    slides_with_notes: int = 3
    slide_count: int = 3


@dataclass
class Calls:
    order: list = field(default_factory=list)


@pytest.fixture
def calls(monkeypatch):
    c = Calls()
    monkeypatch.setattr(
        ingest_cli, "capture_slides",
        lambda *a, **k: (c.order.append("capture"), FakeCapture())[1],
    )
    monkeypatch.setattr(
        ingest_cli, "extract_text",
        lambda *a, **k: (c.order.append("ocr"), FakeOCR())[1],
    )
    monkeypatch.setattr(
        ingest_cli, "align_transcript",
        lambda *a, **k: (c.order.append("align"), FakeAligned())[1],
    )
    monkeypatch.setattr(
        ingest_cli, "generate_notes",
        lambda *a, **k: (c.order.append("notes"), FakeNotes())[1],
    )
    return c


def test_runs_all_phases_in_order(calls, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert ingest_cli.main(["video.mp4", "-o", "out"]) == 0
    assert calls.order == ["capture", "ocr", "align", "notes"]


def test_skip_flags(calls, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert ingest_cli.main(
        ["video.mp4", "--skip-ocr", "--skip-align", "--skip-notes"]
    ) == 0
    assert calls.order == ["capture"]


def test_notes_skipped_without_api_key(calls, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert ingest_cli.main(["video.mp4"]) == 0
    assert "notes" not in calls.order
    assert calls.order == ["capture", "ocr", "align"]


def test_ocr_failure_does_not_stop_pipeline(calls, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    def broken_ocr(*a, **k):
        calls.order.append("ocr")
        raise RuntimeError("tesseract not installed")
    monkeypatch.setattr(ingest_cli, "extract_text", broken_ocr)

    assert ingest_cli.main(["video.mp4"]) == 0
    assert calls.order == ["capture", "ocr", "align", "notes"]


def test_missing_transcript_does_not_stop_pipeline(calls, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    def no_subs(*a, **k):
        calls.order.append("align")
        raise RuntimeError("No subtitles available")
    monkeypatch.setattr(ingest_cli, "align_transcript", no_subs)

    assert ingest_cli.main(["video.mp4"]) == 0
    assert calls.order == ["capture", "ocr", "align", "notes"]


def test_capture_failure_is_fatal(calls, monkeypatch):
    def broken_capture(*a, **k):
        raise RuntimeError("could not open video")
    monkeypatch.setattr(ingest_cli, "capture_slides", broken_capture)

    assert ingest_cli.main(["video.mp4"]) == 1
    assert calls.order == []


def test_zero_slides_exits_nonzero(calls, monkeypatch):
    monkeypatch.setattr(ingest_cli, "capture_slides", lambda *a, **k: FakeCapture(0))
    assert ingest_cli.main(["video.mp4"]) == 1
