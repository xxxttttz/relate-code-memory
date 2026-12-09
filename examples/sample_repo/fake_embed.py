"""Deterministic toy embedding for the bundled sample repo."""

import hashlib
import math


def _seed(token):
    """Seed a stable pseudo-random value from a token."""
    return int(hashlib.sha256(token.encode()).hexdigest()[:8], 16)


def _center(vector):
    """Center a vector and normalize it to unit length."""
    mean = sum(vector) / len(vector)
    centered = [v - mean for v in vector]
    norm = math.sqrt(sum(v * v for v in centered)) or 1.0
    return [v / norm for v in centered]


def embed(text):
    """Embed text into a vector."""
    vector = [0.0] * 16
    for token in text.lower().split():
        vector[_seed(token) % 16] += 1.0
    return _center(vector)
