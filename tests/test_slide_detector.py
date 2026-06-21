import numpy as np

from slide_capture.slide_detector import SlideDetector


def make_slide(seed: int, size: int = 64) -> np.ndarray:
    """Deterministic, visually distinct grayscale 'slide'."""
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(size, size), dtype=np.uint8)


def feed(detector: SlideDetector, sequence):
    """sequence: list of (timestamp, frame). Returns committed events."""
    events = []
    for ts, frame in sequence:
        ev = detector.process(ts, frame)
        if ev is not None:
            events.append(ev)
    return events


def test_detects_three_distinct_slides_with_debounce():
    a, b = make_slide(1), make_slide(2)
    # A (0,1,2) -> B (3,4,5) -> A again (6,7,8)
    seq = [(float(t), a) for t in range(3)]
    seq += [(float(t), b) for t in range(3, 6)]
    seq += [(float(t), a) for t in range(6, 9)]

    events = feed(SlideDetector(stability=2), seq)

    assert [e.index for e in events] == [1, 2, 3]
    # First A committed after stability window (t=1), appeared at t=0.
    assert events[0].appeared_at == 0.0
    assert events[0].committed_at == 1.0
    assert events[1].appeared_at == 3.0
    assert events[2].appeared_at == 6.0


def test_stable_single_slide_commits_once():
    a = make_slide(7)
    seq = [(float(t), a) for t in range(10)]
    events = feed(SlideDetector(stability=2), seq)
    assert len(events) == 1
    assert events[0].index == 1


def test_stability_one_commits_immediately():
    a, b = make_slide(1), make_slide(2)
    seq = [(0.0, a), (1.0, b)]
    events = feed(SlideDetector(stability=1), seq)
    assert [e.committed_at for e in events] == [0.0, 1.0]


def test_transition_flicker_is_debounced():
    a, b, t = make_slide(1), make_slide(2), make_slide(99)
    # A is stable, then a single transition frame, then B settles.
    seq = [(0.0, a), (1.0, a), (2.0, t), (3.0, b), (4.0, b)]
    events = feed(SlideDetector(stability=2), seq)
    # The lone transition frame `t` never stays for `stability` samples.
    assert [e.index for e in events] == [1, 2]
    assert events[1].appeared_at == 3.0


def test_reset_clears_state():
    a = make_slide(3)
    d = SlideDetector(stability=1)
    feed(d, [(0.0, a)])
    d.reset()
    # After reset the same slide is treated as brand new again.
    ev = d.process(5.0, a)
    assert ev is not None and ev.index == 1
