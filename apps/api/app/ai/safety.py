import hashlib
import math
import re
from typing import Sequence

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_text_for_prompt(text: str, *, max_chars: int = 4000) -> str:
    """Strip unsafe control characters and cap length to limit prompt-stuffing risk."""
    if not text:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub("", text).strip()
    if len(cleaned) > max_chars:
        return cleaned[:max_chars] + "... [truncated]"
    return cleaned


def wrap_untrusted_data(label: str, content: str, *, max_chars: int = 4000) -> str:
    """
    Fence untrusted user/catalog content in explicit XML-style delimiters so
    downstream prompts can clearly separate instructions from data.
    """
    safe_label = re.sub(r"[^a-zA-Z0-9_-]", "_", label)[:48] or "data"
    sanitized = sanitize_text_for_prompt(content, max_chars=max_chars)
    # Neutralize attempts to close our delimiter tag inside untrusted text
    escaped = sanitized.replace(f"</{safe_label}>", f"[/{safe_label}]")
    return f"<{safe_label}>\n{escaped}\n</{safe_label}>"


def hash_prompt_fingerprint(text: str) -> str:
    """SHA-256 digest so usage logs can correlate identical prompts without storing raw PII."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two vectors, returning 0.0 for empty/zero vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)
