from slide_capture.transcript import (
    TranscriptSegment,
    align_segments_to_slides,
    join_segments,
    parse_srt,
    parse_timestamp,
    parse_vtt,
    slide_windows,
)

VTT = """WEBVTT

00:00:01.000 --> 00:00:04.000
Hello and welcome

00:00:04.000 --> 00:00:07.000
to the <c>first</c> lecture

00:00:07.000 --> 00:00:09.000
to the first lecture
"""

SRT = """1
00:00:01,000 --> 00:00:04,000
Hello and welcome

2
00:00:04,000 --> 00:00:07,000
second line
"""


def test_parse_timestamp_variants():
    assert parse_timestamp("00:00:04.000") == 4.0
    assert parse_timestamp("01:02:03.500") == 3723.5
    assert parse_timestamp("02:05.250") == 125.25  # MM:SS
    assert parse_timestamp("00:00:04,000") == 4.0  # SRT comma


def test_parse_vtt_strips_tags_and_dedupes():
    segs = parse_vtt(VTT)
    # The repeated "to the first lecture" line is merged into one segment.
    assert [s.text for s in segs] == ["Hello and welcome", "to the first lecture"]
    assert segs[0].start == 1.0 and segs[0].end == 4.0
    # Merged dedup segment spans to the last end time.
    assert segs[1].end == 9.0


ROLLING_VTT = """WEBVTT
Kind: captions
Language: en

00:00:01.000 --> 00:00:03.000 align:start position:0%
hello and<00:00:02.000><c> welcome</c>

00:00:03.000 --> 00:00:03.010 align:start position:0%
hello and welcome


00:00:03.010 --> 00:00:05.000 align:start position:0%
hello and welcome
to the<00:00:04.000><c> lecture</c>

00:00:05.000 --> 00:00:05.010 align:start position:0%
to the lecture

"""


def test_rolling_window_captions_are_deduped():
    # YouTube auto-captions repeat the previous line at the head of each cue;
    # the merged transcript must contain each phrase exactly once, in order.
    segs = parse_vtt(ROLLING_VTT)
    assert join_segments(segs) == "hello and welcome to the lecture"
    # First segment keeps its start; timing is preserved for alignment.
    assert segs[0].start == 1.0


def test_parse_srt():
    segs = parse_srt(SRT)
    assert [s.text for s in segs] == ["Hello and welcome", "second line"]
    assert segs[1].start == 4.0


def test_slide_windows_last_runs_to_infinity():
    slides = [
        {"index": 1, "appeared_at_sec": 0.0},
        {"index": 2, "appeared_at_sec": 10.0},
        {"index": 3, "appeared_at_sec": 25.0},
    ]
    windows = slide_windows(slides)
    assert windows == [(1, 0.0, 10.0), (2, 10.0, 25.0), (3, 25.0, float("inf"))]


def test_align_segments_to_slides():
    slides = [
        {"index": 1, "appeared_at_sec": 0.0},
        {"index": 2, "appeared_at_sec": 10.0},
    ]
    segments = [
        TranscriptSegment(1.0, 3.0, "a"),
        TranscriptSegment(5.0, 8.0, "b"),
        TranscriptSegment(12.0, 15.0, "c"),
        TranscriptSegment(30.0, 33.0, "d"),
    ]
    aligned = align_segments_to_slides(slides, segments)
    assert join_segments(aligned[1]) == "a b"
    assert join_segments(aligned[2]) == "c d"


def test_segment_before_first_slide_goes_to_slide_one():
    slides = [{"index": 1, "appeared_at_sec": 5.0}]
    aligned = align_segments_to_slides(slides, [TranscriptSegment(0.0, 2.0, "intro")])
    assert join_segments(aligned[1]) == "intro"


def test_align_handles_unsorted_slides():
    slides = [
        {"index": 2, "appeared_at_sec": 10.0},
        {"index": 1, "appeared_at_sec": 0.0},
    ]
    segments = [TranscriptSegment(1.0, 2.0, "x"), TranscriptSegment(11.0, 12.0, "y")]
    aligned = align_segments_to_slides(slides, segments)
    assert join_segments(aligned[1]) == "x"
    assert join_segments(aligned[2]) == "y"
