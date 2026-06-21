# youtube-lecture-ingestor

Ingest YouTube lectures into structured, searchable knowledge.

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
- **Slide detection** (`slide_detector.py`): compares frames with a 64-bit
  difference hash (dHash). A slide is only saved once it has stayed visually
  **stable** for a few samples (debounces fade/animation transitions) and is
  **different enough** from the last saved slide (deduplication). This module is
  pure NumPy and fully unit-tested without video/network.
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
  "params": { "interval_sec": 1.0, "change_threshold": 10, "stability": 2 },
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
| `--change-threshold` | Min hash distance vs. last slide to count as new | `10` |
| `--stable-distance` | Frames within this distance are the same scene | `4` |
| `--stability` | Consecutive stable samples required before capture | `2` |
| `--max-width` | Downscale saved slides to this width (`0` = off) | `1280` |
| `--discard-video` | Delete the downloaded video after capture | off |

If slides are being **missed**, lower `--change-threshold`. If you get
**duplicates** on busy/animated slides, raise `--change-threshold` or
`--stability`.

### Programmatic API

```python
from slide_capture import capture_slides, CaptureConfig

result = capture_slides(
    "https://youtu.be/VIDEO_ID",
    "output/",
    CaptureConfig(interval_sec=1.0, change_threshold=10, stability=2),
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

## Roadmap

- **Phase 0 — Slide capture core** ✅
- **Phase 1 — OCR / text extraction per slide** ✅
- Phase 2 — Transcript download & alignment to slides
- Phase 3 — Summarisation / structured notes
