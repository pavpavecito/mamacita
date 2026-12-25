"""Token counting utilities using tiktoken with an offline fallback."""

from functools import lru_cache

import tiktoken


@lru_cache(maxsize=4)
def _get_encoding(encoding_name: str) -> tiktoken.Encoding | None:
    """Load a tiktoken encoding, returning None if unavailable offline."""
    try:
        return tiktoken.get_encoding(encoding_name)
    except Exception:
        return None


def count_tokens(text: str, encoding_name: str = "cl100k_base") -> int:
    """Count tokens in text via tiktoken, falling back to len(text) // 4."""
    if not text:
        return 0
    enc = _get_encoding(encoding_name)
    if enc is None:
        return len(text) // 4
    try:
        return len(enc.encode(text))
    except Exception:
        return len(text) // 4
