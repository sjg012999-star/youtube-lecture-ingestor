"""Render a Phase 0-3 output directory into a single self-contained HTML viewer.

    python scripts/build_viewer.py <output_dir> [-o viewer.html]

Reads ``<output_dir>/manifest.json`` and lays out each slide as a card:
thumbnail on the left, OCR text / spoken transcript / study notes on the right.
Images are referenced by relative filename, so open the HTML from inside the
output directory (the default output path keeps it there).
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.6 -apple-system, "Apple SD Gothic Neo", "Segoe UI", sans-serif;
       background: #f5f5f7; color: #1d1d1f; }
header { position: sticky; top: 0; background: #1d1d1f; color: #fff; padding: 16px 24px; z-index: 10; }
header h1 { margin: 0 0 4px; font-size: 18px; }
header .meta { font-size: 13px; opacity: .8; }
.overview { max-width: 1100px; margin: 20px auto; padding: 16px 24px; background: #fff;
            border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,.08); }
.overview h2 { margin-top: 0; font-size: 16px; }
main { max-width: 1100px; margin: 0 auto 60px; padding: 0 16px; }
.card { display: flex; gap: 20px; background: #fff; border-radius: 12px; padding: 16px;
        margin: 16px 0; box-shadow: 0 1px 4px rgba(0,0,0,.08); }
.card .thumb { flex: 0 0 320px; }
.card .thumb img { width: 100%; border-radius: 8px; border: 1px solid #ddd; }
.card .thumb .ts { font-size: 12px; color: #86868b; margin-top: 6px; }
.card .body { flex: 1; min-width: 0; }
.card h3 { margin: 0 0 8px; font-size: 15px; }
.field { margin: 10px 0; }
.field .label { font-size: 11px; text-transform: uppercase; letter-spacing: .04em;
                color: #86868b; margin-bottom: 2px; }
.field.ocr .text { white-space: pre-wrap; font-family: ui-monospace, "SF Mono", monospace;
                   font-size: 13px; background: #f5f5f7; padding: 8px 10px; border-radius: 6px; }
.field.spoken .text { color: #333; white-space: pre-line; }
.field.notes .text { background: #fff8e6; padding: 8px 10px; border-radius: 6px;
                     white-space: pre-line; }
.empty { color: #c7c7cc; font-style: italic; }
@media (prefers-color-scheme: dark) {
  body { background: #000; color: #f5f5f7; }
  .overview, .card { background: #1c1c1e; box-shadow: none; }
  .field.ocr .text { background: #2c2c2e; }
  .field.spoken .text { color: #d1d1d6; }
  .field.notes .text { background: #2e2a1e; }
}
"""


def _field(label: str, text: str, cls: str) -> str:
    if not (text or "").strip():
        return ""
    return (
        f'<div class="field {cls}"><div class="label">{label}</div>'
        f'<div class="text">{html.escape(text)}</div></div>'
    )


def build_html(output_dir: str) -> str:
    out = Path(output_dir)
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    slides = manifest.get("slides", [])
    title = manifest.get("title") or "Lecture"

    dur = manifest.get("duration_sec")
    meta_bits = [f"{len(slides)} slides"]
    if dur:
        meta_bits.append(f"{int(dur // 60)}m {int(dur % 60)}s")
    if manifest.get("ocr"):
        meta_bits.append(f"OCR: {manifest['ocr'].get('slides_with_text', 0)} slides")
    if manifest.get("transcript"):
        meta_bits.append(
            f"transcript: {manifest['transcript'].get('slides_with_transcript', 0)} slides"
        )

    parts = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body>",
        f"<header><h1>{html.escape(title)}</h1>"
        f"<div class='meta'>{html.escape(' · '.join(meta_bits))}</div></header>",
    ]

    overview = (manifest.get("notes") or {}).get("overview")
    if overview:
        parts.append(
            f"<div class='overview'><h2>Overview</h2>"
            f"<div>{html.escape(overview)}</div></div>"
        )

    parts.append("<main>")
    for s in slides:
        idx = s.get("index")
        ts = s.get("captured_at_sec", s.get("appeared_at_sec", 0))
        img = html.escape(s.get("image_path", ""))
        body = (
            _field("On slide (OCR)", s.get("text", ""), "ocr")
            + _field("Spoken", s.get("transcript", ""), "spoken")
            + _field("Study notes", s.get("notes", ""), "notes")
        ) or "<div class='empty'>No text detected.</div>"
        parts.append(
            f"<div class='card' id='slide-{idx}'>"
            f"<div class='thumb'><img loading='lazy' src='{img}' alt='slide {idx}'>"
            f"<div class='ts'>#{idx} · {ts:.0f}s</div></div>"
            f"<div class='body'><h3>Slide {idx}</h3>{body}</div></div>"
        )
    parts.append("</main></body></html>")
    return "".join(parts)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Build an HTML viewer from a pipeline output dir.")
    p.add_argument("output_dir", help="Directory containing manifest.json and slide images")
    p.add_argument(
        "-o", "--output", default=None,
        help="HTML file path (default: <output_dir>/viewer.html)",
    )
    args = p.parse_args(argv)
    dest = Path(args.output) if args.output else Path(args.output_dir) / "viewer.html"
    dest.write_text(build_html(args.output_dir), encoding="utf-8")
    print(dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
