# youtube-lecture-ingestor

[![CI](https://github.com/sjg012999-star/youtube-lecture-ingestor/actions/workflows/ci.yml/badge.svg)](https://github.com/sjg012999-star/youtube-lecture-ingestor/actions/workflows/ci.yml)

Ingest YouTube lectures into structured, searchable knowledge.

## Quick start — one command

```bash
lecture-ingest "https://youtu.be/VIDEO_ID" -o output/
```

Runs the whole pipeline: capture slides → OCR → align spoken transcript →
generate LLM study notes. Later phases degrade gracefully — if Tesseract isn't
installed or the video has no subtitles, you still get everything the
environment allows (set `ANTHROPIC_API_KEY` for the notes step). Individual
phases remain available as separate commands below.

## Phase 0 — Slide Capture Core ✅

Given a YouTube URL (or a local video file), detect when the slide on screen
changes and save **one image per distinct slide**, with a JSON manifest of
timestamps. This is the foundation later phases build on (OCR, transcript
alignment, summarisation, etc.).

### How it works

```
source ──► download ──► sample frames ──► detect slide change ──► save PNG + manifest
 (URL)    (yt-dlp)      (OpenCV, ~1/s)    (perceptual hash)
```

- **Frame sampling** (`frame_sampler.py`): decodes the video with OpenCV and
  yields one frame per `--interval` seconds (skips intermediate frames cheaply).
- **Slide detection** (`slide_detector.py`): compares frames as an 8×8 grid of
  per-block signatures (dHash + mean luminance). A new slide needs a **broad
  simultaneous change** across the frame, so presenter webcams, mouse cursors
  and other localised motion never fragment a static slide. Every stable scene
  is checked against **all previously captured slides** (ignoring each slide's
  recorded motion regions): a slide the lecturer returns to is recorded as a
  re-appearance — its time window grows, no duplicate is saved. Saved images
  are refreshed with the last *verified* frame of each showing, so
  progressively revealed bullets end up in the picture. Pure NumPy, fully
  unit-tested without video/network.
- **Orchestration** (`capture.py`): wires download → sample → detect → write,
  producing slide PNGs and `manifest.json`.

### Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # numpy, opencv-python, yt-dlp, pytest
# or: pip install -e .
```

### Usage

```bash
# From a YouTube URL
slide-capture "https://www.youtube.com/watch?v=VIDEO_ID" -o output/

# From a local file
slide-capture lecture.mp4 -o output/ --interval 2.0

# Module form
python -m slide_capture <url-or-file> -o output/
```

Output:

```
output/
├── slide_001_0s.png
├── slide_002_47s.png
├── ...
└── manifest.json
```

`manifest.json`:

```json
{
  "source": "https://youtu.be/VIDEO_ID",
  "video_id": "VIDEO_ID",
  "title": "Lecture 1",
  "duration_sec": 3600.0,
  "slide_count": 42,
  "params": { "interval_sec": 1.0, "scene_threshold": 0.4, "dup_threshold": 0.05 },
  "slides": [
    { "index": 1, "appeared_at_sec": 0.0, "captured_at_sec": 1.0,
      "image_path": "slide_001_0s.png", "phash": "9f3c..." }
  ]
}
```

### Tuning

| Flag | Meaning | Default |
| --- | --- | --- |
| `--interval` | Seconds between sampled frames | `1.0` |
| `--scene-threshold` | Fraction of the frame that must change at once to count as a new slide | `0.40` |
| `--dup-threshold` | Below this difference vs. an earlier slide, the scene is that slide re-appearing | `0.05` |
| `--stability` | Consecutive stable samples required before capture | `2` |
| `--max-width` | Downscale saved slides to this width (`0` = off) | `1280` |
| `--discard-video` | Delete the downloaded video after capture | off |

Presenter webcams, mouse cursors and other localised motion are ignored: a new
slide needs a broad simultaneous change, and every stable scene is checked
against all earlier slides so a slide the lecturer returns to extends its time
window instead of duplicating. If slides are **missed**, lower
`--scene-threshold`; if you see **duplicates**, raise `--dup-threshold`
slightly or `--stability`.

### Programmatic API

```python
from slide_capture import capture_slides, CaptureConfig

result = capture_slides(
    "https://youtu.be/VIDEO_ID",
    "output/",
    CaptureConfig(interval_sec=1.0, scene_threshold=0.40, dup_threshold=0.05),
)
print(result.slide_count, "slides")
```

### Tests

```bash
pytest            # detector + hashing logic (no video/network needed)
```

> Note: progressive single-file streams (default ≤720p) are used so **ffmpeg is
> not required**. For higher resolutions that need stream merging, install
> ffmpeg and pass a custom format via the API (`CaptureConfig.download_format`).

> TLS note: on Python builds without a usable system CA bundle (e.g. the
> python.org macOS installer), yt-dlp would otherwise fail with
> `CERTIFICATE_VERIFY_FAILED`. The download paths call `net.ensure_ca_bundle()`,
> which points OpenSSL at `certifi`'s bundle automatically (respecting an
> existing `SSL_CERT_FILE`), so no manual setup is needed.

## Phase 1 — OCR Text Extraction ✅

Reads a Phase 0 output directory and runs OCR over every captured slide,
enriching the manifest and producing readable text files.

```
output/ (from Phase 0)            output/ (after Phase 1)
├── slide_001_0s.png      ──►     ├── slide_001_0s.png
├── manifest.json                 ├── manifest.json        # slides now carry `text`
                                  ├── text/
                                  │   └── slide_001_0s.txt  # one .txt per slide
                                  └── transcript.txt        # all slide text, in order
```

- **OCR engine** (`ocr.py`): a small `OCREngine` interface with a Tesseract
  backend (`pytesseract`). The interface is injectable, so the pipeline is
  unit-tested with a fake engine — no Tesseract needed for tests. Other backends
  (EasyOCR, cloud OCR) can be added behind the same interface.
- **Pipeline** (`text_extraction.py`): loads `manifest.json`, OCRs each slide,
  merges `text` / `ocr_confidence` back into the manifest, and writes per-slide
  `.txt` files plus a combined `transcript.txt`.

### Install (Phase 1)

Needs the system Tesseract binary in addition to the Python deps:

```bash
brew install tesseract tesseract-lang   # macOS; provides eng, kor, etc.
pip install -r requirements.txt          # adds pytesseract, pillow
```

### Usage

```bash
# After Phase 0 produced ./output, extract text from its slides
slide-ocr output/ --lang eng+kor

# English only, no per-slide text files
slide-ocr output/ --lang eng --no-text-files

# Module form
python -m slide_capture.ocr_cli output/ --lang eng+kor
```

Enriched `manifest.json` slide entry:

```json
{
  "index": 1, "image_path": "slide_001_0s.png",
  "appeared_at_sec": 0.0, "captured_at_sec": 1.0, "phash": "9f3c...",
  "text": "Lecture 1: Introduction\n...", "ocr_confidence": 88.4, "ocr_lang": "eng+kor"
}
```

### Programmatic API (Phase 1)

```python
from slide_capture import extract_text, TextExtractionConfig

result = extract_text("output/", TextExtractionConfig(lang="eng+kor"))
print(result.slides_with_text, "/", result.slide_count, "slides had text")
```

## Phase 2 — Transcript Alignment ✅

Attaches the *spoken* transcript to each slide by timestamp, so you know what was
said while each slide was on screen.

- **Parsing** (`transcript.py`): pure WebVTT / SRT parsers (strip caption tags,
  dedupe repeated auto-caption lines) plus the alignment logic — each slide owns
  the time from when it appeared until the next slide appears. Fully unit-tested
  offline.
- **Pipeline** (`transcript_pipeline.py`): gets subtitles (explicit file,
  injected fetcher, or yt-dlp from the manifest's URL), aligns them, writes a
  `transcript` field per slide and a combined `aligned.md` (OCR text + spoken).

### Usage

```bash
# Download captions for the manifest's source URL and align them
slide-align output/ --langs en,ko

# Use a local subtitle file instead of downloading
slide-align output/ --subtitle lecture.en.vtt

# Module form
python -m slide_capture.transcript_cli output/
```

`aligned.md` (excerpt):

```markdown
## Slide 1 (1.0s)
![slide 1](slide_001_0s.png)
**On slide (OCR):**

Lecture 1: Introduction
**Spoken:**

Hello and welcome to the first lecture ...
```

### Programmatic API (Phase 2)

```python
from slide_capture import align_transcript, TranscriptConfig

result = align_transcript("output/", TranscriptConfig(langs="en,ko"))
print(result.slides_with_transcript, "/", result.slide_count, "slides aligned")
```

## Phase 3 — Study Notes (LLM) ✅

Summarises each slide's OCR text + spoken transcript into structured study notes,
then synthesises a lecture-level overview.

- **Summariser** (`summarizer.py`): a small `Summarizer` interface with a Claude
  backend (the official `anthropic` SDK, model `claude-opus-4-8`, adaptive
  thinking + streaming). The interface is injectable and the prompt-building
  functions are pure, so the pipeline is unit-tested with a fake engine — no API
  key or network needed for tests.
- **Pipeline** (`notes_pipeline.py`): loads `manifest.json`, builds a per-slide
  prompt from `text` (Phase 1) and `transcript` (Phase 2), writes a `notes` field
  per slide, generates an overview from the per-slide notes, and writes a
  readable `notes.md`.

### Install (Phase 3)

```bash
pip install -r requirements.txt        # adds anthropic
export ANTHROPIC_API_KEY=sk-ant-...    # required at run time (not for tests)
```

### Usage

```bash
# After Phases 0-2 produced ./output (slides + OCR + transcript)
slide-notes output/

# Force an output language and spend more on reasoning
slide-notes output/ --language Korean --effort max

# English only, skip the lecture overview, no notes.md
slide-notes output/ --language English --no-overview --no-files

# Module form
python -m slide_capture.notes_cli output/
```

Enriched `manifest.json`: each slide gains a `notes` field, plus a top-level
`notes` block with the model, language, and the lecture `overview`. `notes.md`
combines the overview and per-slide notes into a readable document.

### Programmatic API (Phase 3)

```python
from slide_capture import generate_notes, NotesConfig

result = generate_notes("output/", NotesConfig(language="auto", effort="high"))
print(result.slides_with_notes, "/", result.slide_count, "slides summarised")
```

## End-to-end

```bash
# One shot (recommended):
lecture-ingest "https://youtu.be/VIDEO_ID" -o output/

# Or phase by phase:
slide-capture "https://youtu.be/VIDEO_ID" -o output/   # Phase 0: slides
slide-ocr     output/ --lang eng+kor                   # Phase 1: text on slides
slide-align   output/ --langs en,ko                    # Phase 2: spoken transcript
slide-notes   output/                                  # Phase 3: LLM study notes
# -> output/manifest.json: image + OCR text + transcript + notes per slide
# -> output/aligned.md   : OCR + spoken, combined
# -> output/notes.md     : overview + per-slide study notes
```

## Roadmap

- **Phase 0 — Slide capture core** ✅
- **Phase 1 — OCR / text extraction per slide** ✅
- **Phase 2 — Transcript download & alignment to slides** ✅
- **Phase 3 — Summarisation / structured notes** ✅
