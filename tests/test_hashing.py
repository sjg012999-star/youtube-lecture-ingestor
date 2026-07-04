import numpy as np

from slide_capture.hashing import (
    block_signature,
    changed_blocks,
    dhash,
    hamming_distance,
    hex_hash,
)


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


def test_block_signature_localises_change():
    base = _gradient(1, size=128)
    modified = base.copy()
    modified[:32, :32] = 255  # blank out the top-left corner only

    sig_a = block_signature(base, grid=8)
    sig_b = block_signature(modified, grid=8)
    changed = changed_blocks(sig_a, sig_b)

    assert len(sig_a) == 64
    # Only the corner blocks change; the rest of the frame is untouched.
    assert 1 <= sum(changed) <= 8
    changed_indices = {i for i, c in enumerate(changed) if c}
    assert changed_indices <= {r * 8 + c for r in range(3) for c in range(3)}


def test_block_signature_identical_frames_no_change():
    base = _gradient(2, size=128)
    sig = block_signature(base, grid=8)
    assert not any(changed_blocks(sig, sig))
