from __future__ import annotations

import hashlib
import math
import re
import httpx
from app.config import Settings

EMBEDDING_DIM = 768


def local_deterministic_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic unit-normalized feature-hashing embedding over tokens and bigrams.

    Used as a zero-dependency fallback when Gemini embeddings are unavailable or in offline tests.
    """
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    features = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
    if not features:
        return vec

    for feat in features:
        digest = hashlib.sha256(feat.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0:
        vec = [x / norm for x in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


async def embed_text(text: str, settings: Settings, allow_remote: bool = True) -> tuple[list[float], str]:
    """Embed text via Gemini text-embedding-004 with automatic local deterministic fallback."""
    if allow_remote and settings.gemini_api_key:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.gemini_embedding_model}:embedContent?key={settings.gemini_api_key}"
        )
        payload = {
            "model": f"models/{settings.gemini_embedding_model}",
            "content": {"parts": [{"text": text[:4000]}]},
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    values = resp.json().get("embedding", {}).get("values")
                    if isinstance(values, list) and len(values) == EMBEDDING_DIM:
                        return [float(v) for v in values], settings.gemini_embedding_model
        except Exception:
            pass

    return local_deterministic_embedding(text, EMBEDDING_DIM), "local-hash-768"
