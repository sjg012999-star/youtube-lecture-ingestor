from slide_capture.summarizer import (
    build_overview_prompt,
    build_slide_prompt,
    get_summarizer,
)
import pytest


def test_slide_prompt_includes_ocr_and_transcript():
    prompt = build_slide_prompt(
        index=3, ocr_text="Newton's laws", transcript="Today we cover motion."
    )
    assert "Slide 3" in prompt
    assert "Newton's laws" in prompt
    assert "Today we cover motion." in prompt
    assert "same language" in prompt  # auto language clause


def test_slide_prompt_handles_empty_sources():
    prompt = build_slide_prompt(index=1, ocr_text="", transcript="")
    assert "(no text detected on slide)" in prompt
    assert "(no transcript for this slide)" in prompt


def test_slide_prompt_explicit_language():
    prompt = build_slide_prompt(
        index=1, ocr_text="x", transcript="y", language="Korean"
    )
    assert "Write the notes in Korean." in prompt
    assert "same language" not in prompt


def test_overview_prompt_skips_empty_notes_and_lists_slides():
    prompt = build_overview_prompt([(1, "alpha notes"), (2, ""), (3, "gamma notes")])
    assert "Slide 1" in prompt and "alpha notes" in prompt
    assert "gamma notes" in prompt
    assert "Slide 2" not in prompt  # empty note dropped


def test_get_summarizer_unknown_raises():
    with pytest.raises(ValueError):
        get_summarizer("not-a-real-engine")


def test_get_summarizer_claude_does_not_require_sdk_until_called():
    # Constructing the engine must not import anthropic or need an API key.
    engine = get_summarizer("claude", model="claude-opus-4-8")
    assert engine.name == "claude-opus-4-8"
