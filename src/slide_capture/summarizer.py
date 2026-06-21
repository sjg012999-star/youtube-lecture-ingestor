"""LLM summarisation engine for turning slide content into study notes.

The engine is a small interface (like :mod:`ocr`) so the Phase 3 pipeline can be
unit-tested with a fake engine — no network or API key required — and so other
backends can be swapped in behind the same protocol.

Default backend: Claude via the official ``anthropic`` SDK. It needs an API key
in the environment (``ANTHROPIC_API_KEY``). The prompt-building functions are
pure and fully testable offline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol, runtime_checkable

# Default model — Anthropic's most capable model (see the claude-api reference).
DEFAULT_MODEL = "claude-opus-4-8"

SYSTEM_PROMPT = (
    "You are an expert teaching assistant who turns raw lecture material into "
    "clear, well-structured study notes. You are given, for one slide, the text "
    "that appeared on the slide (from OCR, possibly noisy) and a transcript of "
    "what the lecturer said while it was on screen (possibly auto-generated and "
    "imperfect). Reconstruct the intended meaning and write concise notes.\n\n"
    "Rules:\n"
    "- Output GitHub-flavoured Markdown, no top-level heading (the caller adds it).\n"
    "- Lead with a one-sentence summary of the slide's point, then bullet the key "
    "ideas, definitions, formulas, and examples.\n"
    "- Prefer the spoken transcript for explanation and the slide text for "
    "structure/terms; silently fix obvious OCR/caption errors.\n"
    "- Do not invent facts that are not supported by the slide or transcript.\n"
    "- Be concise: notes, not prose."
)

OVERVIEW_SYSTEM_PROMPT = (
    "You are an expert teaching assistant. You are given the per-slide study "
    "notes for a whole lecture, in order. Write a short overview that helps a "
    "student revise: a 2-4 sentence summary of the lecture, then a bulleted list "
    "of the main takeaways. Output GitHub-flavoured Markdown with no top-level "
    "heading. Do not repeat every slide; synthesise."
)


@dataclass
class SummaryResult:
    text: str
    model: str


@runtime_checkable
class Summarizer(Protocol):
    def complete(self, prompt: str, *, system: str) -> str: ...


def _language_clause(language: str) -> str:
    if language and language.lower() not in ("auto", "source", ""):
        return f"\n\nWrite the notes in {language}."
    return (
        "\n\nWrite the notes in the same language as the lecture material "
        "(match the slide text / transcript)."
    )


def build_slide_prompt(
    *, index: int, ocr_text: str, transcript: str, language: str = "auto"
) -> str:
    """Pure: assemble the per-slide summarisation prompt."""
    ocr = ocr_text.strip() or "(no text detected on slide)"
    spoken = transcript.strip() or "(no transcript for this slide)"
    return (
        f"Slide {index}.\n\n"
        f"=== Text on the slide (OCR) ===\n{ocr}\n\n"
        f"=== What the lecturer said (transcript) ===\n{spoken}\n\n"
        "Write study notes for this slide following the rules."
        + _language_clause(language)
    )


def build_overview_prompt(slide_notes: list[tuple[int, str]], language: str = "auto") -> str:
    """Pure: assemble the lecture-overview prompt from per-slide notes."""
    body = "\n\n".join(f"## Slide {idx}\n{notes}" for idx, notes in slide_notes if notes)
    return (
        "Per-slide notes for the full lecture follow.\n\n"
        f"{body}\n\n"
        "Write the lecture overview following the rules." + _language_clause(language)
    )


class ClaudeSummarizer:
    """Summariser backed by Claude via the ``anthropic`` SDK.

    Uses adaptive thinking and streaming (with ``get_final_message``) so larger
    overview requests don't hit request timeouts.
    """

    def __init__(
        self,
        *,
        model: str = DEFAULT_MODEL,
        effort: str = "high",
        max_tokens: int = 8000,
    ) -> None:
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self._client = None

    @property
    def name(self) -> str:
        return self.model

    def _get_client(self):
        if self._client is None:
            try:
                import anthropic  # noqa: PLC0415
            except ImportError as exc:
                raise RuntimeError(
                    "The Claude summariser requires the anthropic SDK. Install "
                    "with: pip install anthropic\n"
                    "and set ANTHROPIC_API_KEY in your environment."
                ) from exc
            self._client = anthropic.Anthropic()
        return self._client

    def complete(self, prompt: str, *, system: str) -> str:
        client = self._get_client()
        with client.messages.stream(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            message = stream.get_final_message()
        return "".join(
            block.text for block in message.content if block.type == "text"
        ).strip()


def get_summarizer(name: str = "claude", **kwargs) -> Summarizer:
    """Factory for summarisation engines by name."""
    if name in ("claude", "anthropic"):
        return ClaudeSummarizer(**kwargs)
    raise ValueError(f"Unknown summariser: {name!r}")
