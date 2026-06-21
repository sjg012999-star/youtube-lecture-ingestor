import json

import pytest

from slide_capture.transcript import TranscriptSegment
from slide_capture.transcript_pipeline import TranscriptConfig, align_transcript


def _manifest(tmp_path, slides, source="https://youtu.be/abc"):
    manifest = {"source": source, "slides": slides}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path


def test_align_transcript_enriches_manifest_with_injected_segments(tmp_path):
    slides = [
        {"index": 1, "appeared_at_sec": 0.0, "captured_at_sec": 1.0,
         "image_path": "s1.png", "text": "Intro"},
        {"index": 2, "appeared_at_sec": 10.0, "captured_at_sec": 11.0,
         "image_path": "s2.png", "text": "Body"},
    ]
    _manifest(tmp_path, slides)
    segments = [
        TranscriptSegment(2.0, 4.0, "hello"),
        TranscriptSegment(12.0, 14.0, "world"),
    ]

    result = align_transcript(str(tmp_path), TranscriptConfig(), segments=segments)

    assert result.slides_with_transcript == 2
    assert result.segment_count == 2

    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["slides"][0]["transcript"] == "hello"
    assert manifest["slides"][1]["transcript"] == "world"
    assert manifest["transcript"]["slides_with_transcript"] == 2

    # aligned.md combines OCR + spoken text.
    aligned = (tmp_path / "aligned.md").read_text()
    assert "Slide 1" in aligned and "hello" in aligned and "Intro" in aligned


def test_fetcher_is_used_when_no_segments(tmp_path):
    slides = [{"index": 1, "appeared_at_sec": 0.0, "image_path": "s1.png"}]
    _manifest(tmp_path, slides)
    called = {"n": 0}

    def fetcher():
        called["n"] += 1
        return [TranscriptSegment(0.5, 1.0, "from fetcher")]

    align_transcript(str(tmp_path), TranscriptConfig(), fetcher=fetcher)

    assert called["n"] == 1
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["slides"][0]["transcript"] == "from fetcher"


def test_subtitle_file_path_is_parsed(tmp_path):
    slides = [{"index": 1, "appeared_at_sec": 0.0, "image_path": "s1.png"}]
    _manifest(tmp_path, slides, source="local.mp4")  # non-URL source
    sub = tmp_path / "subs.vtt"
    sub.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nfrom file\n", encoding="utf-8"
    )

    align_transcript(
        str(tmp_path), TranscriptConfig(subtitle_path=str(sub))
    )
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["slides"][0]["transcript"] == "from file"


def test_non_url_source_without_subtitle_raises(tmp_path):
    slides = [{"index": 1, "appeared_at_sec": 0.0, "image_path": "s1.png"}]
    _manifest(tmp_path, slides, source="local.mp4")
    with pytest.raises(RuntimeError):
        align_transcript(str(tmp_path), TranscriptConfig())


def test_missing_manifest_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        align_transcript(str(tmp_path), TranscriptConfig(), segments=[])
