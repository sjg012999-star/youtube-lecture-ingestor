"""Stateful slide-change detector, robust to localised on-screen motion.

Fed a stream of sampled grayscale frames in chronological order, it emits one
:class:`SlideEvent` per slide *appearance*. Design, in priority order:

* **Scene changes are global and unmasked.** Frames are compared as a
  ``grid x grid`` per-block signature; a new scene needs a broad, simultaneous
  change (``scene_threshold`` of all blocks). Localised motion — a presenter
  webcam, a mouse cursor — perturbs only its own blocks and stays under the
  threshold, while a real slide flip changes most of the frame at once. Using
  *all* blocks keeps this decision free of feedback loops: no online mask can
  "eat" a slow transition.
* **Duplicates are rejected with per-slide motion masks.** While a slide is on
  screen, the detector records which blocks ever deviated from its committed
  snapshot — by construction, the presenter/cursor regions. When a newly stable
  scene is compared against previously captured slides, each comparison ignores
  that slide's recorded motion blocks, so a re-shown slide matches (~0
  difference over the static slide area) while a *sibling* slide that differs
  only in its text does not. A match is emitted as a re-appearance
  (``is_new=False``) so the caller extends the slide's time window instead of
  storing a duplicate. This also absorbs scene-threshold false positives: a
  presenter lunge that momentarily trips the threshold just re-matches the
  current slide.
* **Frames are trusted conservatively.** ``on_committed_scene`` is True only
  when a sample deviates from the current slide in (almost) no *new* blocks —
  known motion regions may keep churning, but the moment fresh area starts
  changing (a transition beginning) frames stop being trusted, so the caller
  never saves a transition frame as the slide's image.
* **Transitions are debounced.** A scene must stay stable for ``stability``
  consecutive samples before it commits.

The detector is intentionally free of OpenCV / IO so it can be unit-tested with
synthetic NumPy frames.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from .hashing import BlockSignature, block_signature, changed_blocks, dhash
from .models import SlideEvent


class SlideDetector:
    def __init__(
        self,
        *,
        grid: int = 8,
        block_hash_size: int = 8,
        block_bit_threshold: int = 16,
        scene_threshold: float = 0.40,
        dup_threshold: float = 0.05,
        stability: int = 2,
        trust_epsilon: float = 0.08,
    ) -> None:
        """
        Args:
            grid: frame is compared as a ``grid x grid`` block signature.
            block_hash_size: per-block dHash size (8 -> 64 bits per block,
                fine enough to see text-level differences between slides).
            block_bit_threshold: bits a block hash must differ by to count as
                a changed block (absorbs compression noise).
            scene_threshold: fraction of all blocks that must change at once
                for the scene to count as a new candidate slide. Must sit above
                the presenter-motion noise floor and below a real slide flip.
            dup_threshold: if a candidate differs from a committed slide in
                fewer than this fraction of that slide's *static* blocks, it is
                that slide re-appearing, not a new one.
            stability: consecutive stable samples required before a candidate
                is committed (debounces transitions). 1 == commit on sight.
            trust_epsilon: a frame is a trustworthy image of the current slide
                only if at most this fraction of blocks deviates in *new*
                (previously static) areas.
        """
        if stability < 1:
            raise ValueError("stability must be >= 1")
        if not 0.0 < scene_threshold <= 1.0:
            raise ValueError("scene_threshold must be in (0, 1]")
        self.grid = grid
        self.block_hash_size = block_hash_size
        self.block_bit_threshold = block_bit_threshold
        self.scene_threshold = scene_threshold
        self.dup_threshold = dup_threshold
        self.stability = stability
        self.trust_epsilon = trust_epsilon
        self.reset()

    def reset(self) -> None:
        self._committed: list[tuple[int, BlockSignature]] = []  # (index, signature)
        self._motion: dict[int, np.ndarray] = {}  # index -> blocks seen moving
        self._next_index = 1
        self._current_index: Optional[int] = None
        self._window_deviated: Optional[np.ndarray] = None
        self._cand_sig: Optional[BlockSignature] = None
        self._cand_count = 0
        self._cand_appeared_at = 0.0
        self._cand_committed = False
        # First timestamp at which the screen stopped matching the committed
        # scene (None while we are still on it). Survives transition churn.
        self._scene_left_at: Optional[float] = None
        # True when the sample just processed matched the on-screen committed
        # slide — i.e. the frame is a trustworthy image of that slide.
        self.on_committed_scene = False

    # -- internals ----------------------------------------------------------

    def _changed(self, sig_a: BlockSignature, sig_b: BlockSignature) -> np.ndarray:
        return np.asarray(
            changed_blocks(sig_a, sig_b, self.block_bit_threshold)
        )

    def _match_committed(self, sig: BlockSignature) -> Optional[int]:
        """Index of the committed slide this signature matches, if any.

        Each comparison ignores the blocks that were observed moving while that
        slide was on screen (presenter, cursor): a re-shown slide then matches
        near-perfectly, while a different slide still differs across the static
        slide area. If a slide's motion covers most of the frame, fall back to
        a global comparison rather than matching on nothing.
        """
        n_blocks = len(sig)
        best_idx, best_frac = None, 1.0
        for idx, committed_sig in self._committed:
            changed = self._changed(sig, committed_sig)
            motion = self._motion.get(idx)
            if motion is not None:
                static = ~motion
                n_static = int(static.sum())
                if n_static >= max(1, n_blocks // 2):
                    frac = float((changed & static).sum()) / n_static
                else:
                    frac = float(changed.sum()) / n_blocks
            else:
                frac = float(changed.sum()) / n_blocks
            if frac < best_frac:
                best_idx, best_frac = idx, frac
        if best_idx is not None and best_frac < self.dup_threshold:
            return best_idx
        return None

    def _record_motion(self, index: int) -> None:
        """Fold the just-finished window's deviating blocks into the slide's
        persistent motion mask."""
        if self._window_deviated is None:
            return
        prior = self._motion.get(index)
        self._motion[index] = (
            self._window_deviated if prior is None else (prior | self._window_deviated)
        )

    # -- public API ----------------------------------------------------------

    def process(self, timestamp: float, gray: np.ndarray) -> Optional[SlideEvent]:
        """Feed one sampled frame. Returns a :class:`SlideEvent` when a slide
        appearance is committed (new slide, or a known slide re-appearing)."""
        sig = block_signature(gray, self.grid, self.block_hash_size)
        n_blocks = len(sig)
        self.on_committed_scene = False

        deviated = (
            self._changed(sig, self._cand_sig)
            if self._cand_sig is not None
            else np.zeros(n_blocks, dtype=bool)
        )

        scene_changed = (
            self._cand_sig is None
            or float(deviated.sum()) / n_blocks > self.scene_threshold
        )
        if scene_changed:
            # Broad simultaneous change -> new candidate scene. If we just left
            # a *committed* scene, remember when: transition churn may reset the
            # candidate again, but the old slide's window ends at the first
            # deviation.
            if self._cand_committed:
                if self._scene_left_at is None:
                    self._scene_left_at = timestamp
                if self._current_index is not None:
                    self._record_motion(self._current_index)
            self._cand_sig = sig
            self._cand_count = 1
            self._cand_appeared_at = timestamp
            self._cand_committed = False
            self._window_deviated = np.zeros(n_blocks, dtype=bool)
        else:
            self._cand_count += 1
            if self._cand_committed:
                # Still on the current slide. Trust the frame only if it
                # deviates in (almost) no previously-static blocks — known
                # motion regions (presenter, cursor) may churn freely, but
                # fresh deviation means a transition may have started under
                # the scene threshold.
                assert self._window_deviated is not None
                new_deviation = deviated & ~self._window_deviated
                if float(new_deviation.sum()) / n_blocks <= self.trust_epsilon:
                    self.on_committed_scene = True
                    self._scene_left_at = None
                self._window_deviated |= deviated
                return None

        if self._cand_count < self.stability:
            if not scene_changed and self._window_deviated is not None:
                self._window_deviated |= deviated
            return None

        # Candidate held steady long enough -> commit this appearance.
        self._cand_committed = True
        self.on_committed_scene = True
        self._window_deviated = np.zeros(n_blocks, dtype=bool)

        prev_ended = (
            self._scene_left_at
            if self._scene_left_at is not None
            else self._cand_appeared_at
        )
        self._scene_left_at = None

        phash = dhash(gray)
        matched = self._match_committed(self._cand_sig)
        if matched is not None:
            self._current_index = matched
            return SlideEvent(
                index=matched,
                appeared_at=self._cand_appeared_at,
                committed_at=timestamp,
                phash=phash,
                is_new=False,
                prev_scene_ended_at=prev_ended,
            )

        index = self._next_index
        self._next_index += 1
        self._committed.append((index, self._cand_sig))
        self._current_index = index
        return SlideEvent(
            index=index,
            appeared_at=self._cand_appeared_at,
            committed_at=timestamp,
            phash=phash,
            is_new=True,
            prev_scene_ended_at=prev_ended,
        )
