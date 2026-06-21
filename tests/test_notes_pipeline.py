import json

import pytest

from slide_capture.notes_pipeline import NotesConfig, generate_notes


class FakeSummarizer:
    """Records prompts and returns deterministic notes — no network."""

    name = "fake-model"

    def __init__(self):
        self.calls = []

    def complete(self, prompt, *, system):
        self.calls.append((prompt, system))
        if "lecture overview" in prompt.lower() or "Per-slide notes" in prompt:
            return "OVERVIEW: the whole lecture"
        return "NOTES for the slide"


def _manifest(tmp_path, slides):
    (tmp_path / "manifest.json").write_text(
        json.dumps({"source": "https://youtu.be/x", "slides": slides}),
        encoding="utf-8",
    )
    return tmp_path


def test_generate_notes_enriches_manifest_and_writes_markdown(tmp_path):
    slides = [
        {"index": 1, "appeared_at_sec": 0.0, "captured_at_sec": 1.0,
         "image_path": "s1.png", "text": "Intro", "transcript": "welcome"},
        {"index": 2, "appeared_at_sec": 10.0, "captured_at_sec": 11.0,
         "image_path": "s2.png", "text": "Body", "transcript": "details"},
    ]
    _manifest(tmp_path, slides)
    fake = FakeSummarizer()

    result = generate_notes(str(tmp_path), NotesConfig(), summarizer=fake)

    assert result.slides_with_notes == 2
    assert result.has_overview is True
    assert result.model == "fake-model"

    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["slides"][0]["notes"] == "NOTES for the slide"
    assert manifest["notes"]["overview"] == "OVERVIEW: the whole lecture"
    assert manifest["notes"]["slides_with_notes"] == 2

    notes_md = (tmp_path / "notes.md").read_text()
    assert "## Overview" in notes_md
    assert "OVERVIEW: the whole lecture" in notes_md
    assert "Slide 1" in notes_md and "NOTES for the slide" in notes_md

    # 2 slide calls + 1 overview call
    assert len(fake.calls) == 3


def test_slides_without_content_are_skipped(tmp_path):
    slides = [
        {"index": 1, "image_path": "s1.png", "text": "", "transcript": ""},
        {"index": 2, "image_path": "s2.png", "text": "Real", "transcript": ""},
    ]
    _manifest(tmp_path, slides)
    fake = FakeSummarizer()

    result = generate_notes(str(tmp_path), NotesConfig(), summarizer=fake)

    assert result.slides_with_notes == 1
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["slides"][0]["notes"] == ""
    assert manifest["slides"][1]["notes"] == "NOTES for the slide"
    # only slide 2 + overview
    assert len(fake.calls) == 2


def test_no_overview_when_disabled(tmp_path):
    slides = [{"index": 1, "image_path": "s1.png", "text": "x", "transcript": ""}]
    _manifest(tmp_path, slides)
    fake = FakeSummarizer()

    result = generate_notes(
        str(tmp_path), NotesConfig(overview=False), summarizer=fake
    )

    assert result.has_overview is False
    assert len(fake.calls) == 1  # slide only, no overview call


def test_no_overview_when_no_slides_have_content(tmp_path):
    slides = [{"index": 1, "image_path": "s1.png", "text": "", "transcript": ""}]
    _manifest(tmp_path, slides)
    fake = FakeSummarizer()

    result = generate_notes(str(tmp_path), NotesConfig(), summarizer=fake)

    assert result.slides_with_notes == 0
    assert result.has_overview is False
    assert fake.calls == []


def test_no_files_flag_skips_markdown(tmp_path):
    slides = [{"index": 1, "image_path": "s1.png", "text": "x", "transcript": ""}]
    _manifest(tmp_path, slides)

    generate_notes(
        str(tmp_path), NotesConfig(write_files=False), summarizer=FakeSummarizer()
    )

    assert not (tmp_path / "notes.md").exists()


def test_missing_manifest_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        generate_notes(str(tmp_path), NotesConfig(), summarizer=FakeSummarizer())


def test_language_clause_passed_into_slide_prompt(tmp_path):
    slides = [{"index": 1, "image_path": "s1.png", "text": "x", "transcript": "y"}]
    _manifest(tmp_path, slides)
    fake = FakeSummarizer()

    generate_notes(
        str(tmp_path),
        NotesConfig(language="Korean", overview=False),
        summarizer=fake,
    )

    slide_prompt = fake.calls[0][0]
    assert "Write the notes in Korean." in slide_prompt
