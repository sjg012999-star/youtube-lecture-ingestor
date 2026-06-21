"""Stateful slide-change detector.

Fed a stream of sampled grayscale frames in chronological order, it emits one
:class:`SlideEvent` per distinct slide. The design goals:

* **Debounce transitions.** Fades/animations between slides produce a burst of
  in-between frames. A slide is only committed after it has stayed visually
  stable for ``stability`` consecutive samples.
* **Deduplicate.** A new candidate is only committed if it differs from the
  *last committed* slide by at least ``change_threshold`` bits, so a slide that
  briefly flickers or returns identical is not saved twice in a row.

The detector is intentionally free of OpenCV / IO so it can be unit-tested with
synthetic NumPy frames.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from .hashing import dhash, hamming_distance
from .models import SlideEvent


class SlideDetector:
    def __init__(
        self,
        *,
        change_threshold: int = 10,
        stable_distance: int = 4,
        stability: int = 2,
        hash_size: int = 8,
    ) -> None:
        """
        Args:
            change_threshold: minimum Hamming distance from the last committed
                slide for a candidate to count as a genuinely new slide.
            stable_distance: frames within this Hamming distance of the current
                candidate are treated as "the same scene still on screen".
            stability: number of consecutive stable samples required before a
                candidate is committed (debounces transitions). 1 == commit on
                first sight.
            hash_size: dHash grid size (8 -> 64-bit hash).
        """
        if stability < 1:
            raise ValueError("stability must be >= 1")
        self.change_threshold = change_threshold
        self.stable_distance = stable_distance
        self.stability = stability
        self.hash_size = hash_size
        self.reset()

    def reset(self) -> None:
        self._committed_index = 0
        self._last_committed_hash: Optional[int] = None
        self._cand_hash: Optional[int] = None
        self._cand_count = 0
        self._cand_appeared_at = 0.0
        self._cand_committed = False

    def process(self, timestamp: float, gray: np.ndarray) -> Optional[SlideEvent]:
        """Feed one sampled frame. Returns a :class:`SlideEvent` if this sample
        commits a new slide, else ``None``."""
        h = dhash(gray, self.hash_size)

        if self._cand_hash is None or hamming_distance(h, self._cand_hash) > self.stable_distance:
            # Scene changed -> start tracking a new candidate.
            self._cand_hash = h
            self._cand_count = 1
            self._cand_appeared_at = timestamp
            self._cand_committed = False
        else:
            # Same scene still on screen.
            self._cand_count += 1

        if not self._cand_committed and self._cand_count >= self.stability:
            self._cand_committed = True  # decide once per stable run
            is_new = (
                self._last_committed_hash is None
                or hamming_distance(self._cand_hash, self._last_committed_hash)
                >= self.change_threshold
            )
            if is_new:
                self._committed_index += 1
                self._last_committed_hash = self._cand_hash
                return SlideEvent(
                    index=self._committed_index,
                    appeared_at=self._cand_appeared_at,
                    committed_at=timestamp,
                    phash=self._cand_hash,
                )
        return None
