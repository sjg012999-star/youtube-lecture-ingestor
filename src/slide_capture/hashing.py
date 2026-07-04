"""Perceptual hashing for frame comparison.

Implemented with NumPy only so the slide-detection logic can be unit-tested
without OpenCV or any video/network dependency. The hash is a 64-bit dHash
(difference hash): robust to small encoding noise, compression artefacts and
minor rescaling, while still distinguishing genuinely different slides.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _resize_nearest(arr: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    """Nearest-neighbour downscale of a 2D array. Cheap and dependency-free;
    accuracy is sufficient because dHash only looks at relative brightness."""
    h, w = arr.shape
    ys = np.minimum((np.arange(new_h) * h) // new_h, h - 1)
    xs = np.minimum((np.arange(new_w) * w) // new_w, w - 1)
    return arr[np.ix_(ys, xs)]


def dhash(gray: np.ndarray, hash_size: int = 8) -> int:
    """Compute a ``hash_size * hash_size``-bit difference hash of a grayscale image.

    Args:
        gray: 2D array (any numeric dtype) of a single-channel image.
        hash_size: side length of the comparison grid. 8 -> 64-bit hash.

    Returns:
        The hash packed into a Python int.
    """
    if gray.ndim != 2:
        raise ValueError(f"dhash expects a 2D grayscale array, got shape {gray.shape}")

    resized = _resize_nearest(gray.astype(np.float64), hash_size + 1, hash_size)
    # Compare each pixel to its right neighbour -> (hash_size x hash_size) booleans.
    diff = resized[:, 1:] > resized[:, :-1]

    value = 0
    for bit in diff.flatten():
        value = (value << 1) | int(bit)
    return value


def hamming_distance(a: int, b: int) -> int:
    """Number of differing bits between two hashes (0 == identical)."""
    return bin(a ^ b).count("1")


def hex_hash(value: int, hash_size: int = 8) -> str:
    """Render a hash as a fixed-width hex string for manifests/logging."""
    width = (hash_size * hash_size + 3) // 4
    return f"{value:0{width}x}"


@dataclass(frozen=True)
class BlockSignature:
    """Per-block frame signature: a dHash (texture/structure) plus the mean
    luminance of every block, row-major.

    Both are needed: dHash sees gradients, so it distinguishes textures but is
    blind to a flat area changing colour (a white slide background flipping to
    a dark title background hashes almost identically). The block mean catches
    exactly those flat-colour flips.
    """

    hashes: tuple[int, ...]
    means: tuple[float, ...]

    def __len__(self) -> int:
        return len(self.hashes)


def block_signature(
    gray: np.ndarray, grid: int = 8, hash_size: int = 4
) -> BlockSignature:
    """Split the frame into ``grid x grid`` blocks and signature each
    independently (row-major order).

    Localises change: a moving presenter or cursor only perturbs the blocks it
    covers, leaving the rest of the signature untouched — unlike a whole-frame
    hash, where any localised motion perturbs the global bits.
    """
    if gray.ndim != 2:
        raise ValueError(f"block_signature expects a 2D array, got shape {gray.shape}")
    h, w = gray.shape
    hashes: list[int] = []
    means: list[float] = []
    for by in range(grid):
        y0, y1 = (by * h) // grid, ((by + 1) * h) // grid
        for bx in range(grid):
            x0, x1 = (bx * w) // grid, ((bx + 1) * w) // grid
            block = gray[y0:y1, x0:x1]
            hashes.append(dhash(block, hash_size))
            means.append(float(block.mean()))
    return BlockSignature(tuple(hashes), tuple(means))


def changed_blocks(
    sig_a: BlockSignature,
    sig_b: BlockSignature,
    bit_threshold: int = 4,
    mean_threshold: float = 16.0,
) -> list[bool]:
    """Per-block change flags: True where a block's structure changed (hash
    differs by more than ``bit_threshold`` bits) *or* its brightness changed
    (mean luminance differs by more than ``mean_threshold``)."""
    if len(sig_a) != len(sig_b):
        raise ValueError("signatures must have the same number of blocks")
    return [
        hamming_distance(ha, hb) > bit_threshold or abs(ma - mb) > mean_threshold
        for ha, hb, ma, mb in zip(sig_a.hashes, sig_b.hashes, sig_a.means, sig_b.means)
    ]
