import json

import pytest

from slide_capture.ocr import OCRResult
from slide_capture.text_extraction import TextExtractionConfig, extract_text


class FakeEngine:
    """Returns canned text keyed by image filename; records calls."""

    name = "fake"

    def __init__(self, texts):
        self._texts = texts
        self.calls = []

    def image_to_text(self, image_path, lang):
        self.calls.append((image_path, lang))
        for key, value in self._texts.items():
            if image_path.endswith(key):
                return OCRResult(text=value, confidence=91.5)
        return OCRResult(text="", confidence=None)


def _make_phase0_output(tmp_path, slides):
    """Create a minimal Phase 0 output dir: manifest.json + dummy slide files."""
    for s in slides:
        (tmp_path / s["image_path"]).write_bytes(b"\x89PNG\r\n")  # dummy bytes
    manifest = {"source": "x", "slide_count": len(slides), "slides": slides}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path


def test_extract_text_enriches_manifest_and_writes_files(tmp_path):
    slides = [
        {"index": 1, "image_path": "slide_001_0s.png"},
        {"index": 2, "image_path": "slide_002_5s.png"},
    ]
    _make_phase0_output(tmp_path, slides)
    engine = FakeEngine({"slide_001_0s.png": "Hello world", "slide_002_5s.png": "Second"})

    result = extract_text(str(tmp_path), TextExtractionConfig(lang="eng"), engine=engine)

    assert result.slide_count == 2
    assert result.slides_with_text == 2
    assert [s.text for s in result.slides] == ["Hello world", "Second"]

    # Manifest enriched in place.
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["slides"][0]["text"] == "Hello world"
    assert manifest["slides"][0]["ocr_confidence"] == 91.5
    assert manifest["ocr"]["engine"] == "fake"

    # Per-slide text + combined transcript written.
    assert (tmp_path / "text" / "slide_001_0s.txt").read_text() == "Hello world"
    transcript = (tmp_path / "transcript.txt").read_text()
    assert "[slide 1] Hello world" in transcript
    assert "[slide 2] Second" in transcript


def test_passes_lang_to_engine(tmp_path):
    slides = [{"index": 1, "image_path": "slide_001_0s.png"}]
    _make_phase0_output(tmp_path, slides)
    engine = FakeEngine({"slide_001_0s.png": "x"})

    extract_text(str(tmp_path), TextExtractionConfig(lang="eng+kor"), engine=engine)

    assert engine.calls[0][1] == "eng+kor"


def test_missing_image_is_skipped(tmp_path):
    slides = [
        {"index": 1, "image_path": "present.png"},
        {"index": 2, "image_path": "gone.png"},
    ]
    # Only create the first image.
    (tmp_path / "present.png").write_bytes(b"x")
    manifest = {"slides": slides}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    engine = FakeEngine({"present.png": "ok"})

    result = extract_text(str(tmp_path), TextExtractionConfig(lang="eng"), engine=engine)

    assert result.slide_count == 1
    assert result.slides[0].image_path == "present.png"


def test_no_text_files_option(tmp_path):
    slides = [{"index": 1, "image_path": "slide_001_0s.png"}]
    _make_phase0_output(tmp_path, slides)
    engine = FakeEngine({"slide_001_0s.png": "hi"})

    extract_text(
        str(tmp_path),
        TextExtractionConfig(lang="eng", write_text_files=False),
        engine=engine,
    )

    assert not (tmp_path / "text").exists()
    assert not (tmp_path / "transcript.txt").exists()


def test_missing_manifest_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        extract_text(str(tmp_path), TextExtractionConfig(), engine=FakeEngine({}))
