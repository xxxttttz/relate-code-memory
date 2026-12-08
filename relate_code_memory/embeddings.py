"""Deterministic text embeddings for code retrieval (no model, no network).

v2 uses a hashed token embedding so the demo runs anywhere with no API
key and no weight download:

- tokenize on non-alphanumerics + snake_case / CamelCase splits,
- hash each token with SHA-256 into one of ``DIM`` buckets (signed, so
  unrelated tokens cancel rather than pile up),
- L2-normalize.

This is a *placeholder* embedding, in the same spirit as the
``fake_embed`` fixture in the example repo: it captures shared tokens
(``answer`` ~ ``test_answer_…``) but not real semantics. The retrieval
code takes any ``embed(text) -> list[float]`` callable, so swapping in a
real embedding model later is one function change — see ``retrieval.py``.
"""

from __future__ import annotations

import hashlib
import math
import re

DIM = 64

_TOKEN_SPLIT = re.compile(r"[^A-Za-z0-9]+")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def tokenize(text: str) -> list[str]:
    """Split text into lowercase tokens, splitting snake_case and CamelCase."""
    tokens: list[str] = []
    for chunk in _TOKEN_SPLIT.split(text):
        if not chunk:
            continue
        for part in _CAMEL.split(chunk):
            if part:
                tokens.append(part.lower())
    return tokens


def embed_text(text: str, dim: int = DIM) -> list[float]:
    """Deterministic hashed-token embedding, L2-normalized to unit length."""
    vec = [0.0] * dim
    for token in tokenize(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return vec
    return [x / norm for x in vec]
