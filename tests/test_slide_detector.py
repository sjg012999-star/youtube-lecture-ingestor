import numpy as np
import pytest

from slide_capture.slide_detector import SlideDetector

SIZE = 128  # frames are SIZE x SIZE; detector grid is 8x8 -> 16px blocks


def make_slide(seed: int) -> np.ndarray:
    """Deterministic, visually distinct grayscale 'slide'."""
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(SIZE, SIZE), dtype=np.uint8)


def with_presenter(base: np.ndarray, seed: int) -> np.ndarray:
    """Overlay a churning 'presenter webcam' on the right quarter of the frame."""
    rng = np.random.default_rng(1000 + seed)
    frame = base.copy()
    frame[:, -SIZE // 4:] = rng.integers(0, 256, size=(SIZE, SIZE // 4), dtype=np.uint8)
    return frame


def with_cursor(base: np.ndarray, seed: int) -> np.ndarray:
    """Move a small 'mouse cursor' blob around the slide area."""
    rng = np.random.default_rng(2000 + seed)
    frame = base.copy()
    y, x = rng.integers(0, SIZE - 8), rng.integers(0, SIZE // 2)
    frame[y:y + 8, x:x + 8] = 255
    return frame


def feed(detector: SlideDetector, sequence):
    """sequence: list of (timestamp, frame). Returns committed events."""
    events = []
    for ts, frame in sequence:
        ev = detector.process(ts, frame)
        if ev is not None:
            events.append(ev)
    return events


def test_detects_two_distinct_slides():
    a, b = make_slide(1), make_slide(2)
    seq = [(float(t), a) for t in range(4)] + [(float(t), b) for t in range(4, 8)]
    events = feed(SlideDetector(stability=2), seq)
    assert [(e.index, e.is_new) for e in events] == [(1, True), (2, True)]
    assert events[1].appeared_at == 4.0


def test_presenter_motion_does_not_create_new_slides():
    """Regression: a webcam overlay churning every sample must not fragment a
    static slide into many 'new' slides (the 119-slides-for-one-PPT bug)."""
    a = make_slide(1)
    seq = [(float(t), with_presenter(a, seed=t)) for t in range(30)]
    events = feed(SlideDetector(stability=2), seq)
    new = [e for e in events if e.is_new]
    assert len(new) == 1


def test_mouse_cursor_does_not_create_new_slides():
    a = make_slide(3)
    seq = [(float(t), with_cursor(a, seed=t)) for t in range(15)]
    events = feed(SlideDetector(stability=2), seq)
    assert len([e for e in events if e.is_new]) == 1


def test_slide_change_still_detected_with_presenter_overlay():
    a, b = make_slide(1), make_slide(2)
    seq = [(float(t), with_presenter(a, seed=t)) for t in range(10)]
    seq += [(float(t), with_presenter(b, seed=t)) for t in range(10, 20)]
    events = feed(SlideDetector(stability=2), seq)
    new = [e for e in events if e.is_new]
    assert len(new) == 2
    assert new[1].appeared_at == 10.0


def test_returning_slide_is_reappearance_not_duplicate():
    a, b = make_slide(1), make_slide(2)
    seq = [(float(t), a) for t in range(4)]
    seq += [(float(t), b) for t in range(4, 8)]
    seq += [(float(t), a) for t in range(8, 12)]  # lecturer flips back to A
    events = feed(SlideDetector(stability=2), seq)
    assert [(e.index, e.is_new) for e in events] == [
        (1, True), (2, True), (1, False),
    ]
    assert events[2].appeared_at == 8.0


def test_stable_single_slide_commits_once():
    a = make_slide(7)
    events = feed(SlideDetector(stability=2), [(float(t), a) for t in range(10)])
    assert len(events) == 1
    assert events[0].index == 1 and events[0].is_new


def test_transition_flicker_is_debounced():
    a, b, t = make_slide(1), make_slide(2), make_slide(99)
    # A is stable, one transition frame, then B settles.
    seq = [(0.0, a), (1.0, a), (2.0, t), (3.0, b), (4.0, b), (5.0, b)]
    events = feed(SlideDetector(stability=2), seq)
    # The lone transition frame never stays for `stability` samples.
    assert [e.index for e in events] == [1, 2]
    assert events[1].appeared_at == 3.0


def test_transition_marks_when_previous_scene_ended():
    """A fade between slides must not extend the old slide's window: the event
    reports when the old scene *stopped matching*, not when the new one settled."""
    a, b, fade = make_slide(1), make_slide(2), make_slide(50)
    seq = [(0.0, a), (1.0, a), (2.0, a)]
    seq += [(3.0, fade)]                       # old slide left the screen here
    seq += [(4.0, b), (5.0, b), (6.0, b)]
    events = feed(SlideDetector(stability=2), seq)
    assert [e.index for e in events] == [1, 2]
    assert events[1].appeared_at == 4.0
    assert events[1].prev_scene_ended_at == 3.0


def test_on_committed_scene_flags_trustworthy_frames():
    a, b, fade = make_slide(1), make_slide(2), make_slide(50)
    d = SlideDetector(stability=2)
    flags = []
    for ts, frame in [(0.0, a), (1.0, a), (2.0, a), (3.0, fade), (4.0, b), (5.0, b)]:
        d.process(ts, frame)
        flags.append(d.on_committed_scene)
    # a-commit at t=1, still-a at t=2, fade untrusted, b uncommitted then commit
    assert flags == [False, True, True, False, False, True]


def test_stability_one_commits_immediately():
    a, b = make_slide(1), make_slide(2)
    events = feed(SlideDetector(stability=1), [(0.0, a), (1.0, b)])
    assert [e.committed_at for e in events] == [0.0, 1.0]


def test_reset_clears_state():
    a = make_slide(3)
    d = SlideDetector(stability=1)
    feed(d, [(0.0, a)])
    d.reset()
    ev = d.process(5.0, a)
    assert ev is not None and ev.index == 1 and ev.is_new


def test_invalid_params_rejected():
    with pytest.raises(ValueError):
        SlideDetector(stability=0)
    with pytest.raises(ValueError):
        SlideDetector(scene_threshold=0.0)
