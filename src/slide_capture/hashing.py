"""Perceptual hashing for frame comparison.

Implemented with NumPy only so the slide-detection logic can be unit-tested
without OpenCV or any video/network dependency. The hash is a 64-bit dHash
(difference hash): robust to small encoding noise, compression artefacts and
minor rescaling, while still distinguishing genuinely different slides.
"""

from __future__ import annotations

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
