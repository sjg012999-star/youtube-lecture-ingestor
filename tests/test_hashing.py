import numpy as np

from slide_capture.hashing import dhash, hamming_distance, hex_hash


def _gradient(seed: int, size: int = 64) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=(size, size), dtype=np.uint8)


def test_identical_images_have_zero_distance():
    img = _gradient(1)
    assert hamming_distance(dhash(img), dhash(img)) == 0


def test_different_images_differ():
    a, b = _gradient(1), _gradient(2)
    assert hamming_distance(dhash(a), dhash(b)) > 0


def test_horizontal_gradient_hash_is_stable_under_noise():
    base = np.tile(np.linspace(0, 255, 64, dtype=np.uint8), (64, 1))
    noisy = np.clip(base.astype(int) + 3, 0, 255).astype(np.uint8)
    # A monotonic left-to-right gradient hashes the same despite small noise.
    assert hamming_distance(dhash(base), dhash(noisy)) <= 2


def test_hamming_distance_basic():
    assert hamming_distance(0b1010, 0b0001) == 3


def test_hex_hash_width():
    assert hex_hash(0xFF, hash_size=8) == "00000000000000ff"
