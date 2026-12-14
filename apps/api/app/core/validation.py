import ipaddress
import re
from typing import Any, Optional
from urllib.parse import urlparse

from app.core.config import get_settings
from app.core.errors import BadRequestError

CONTENT_TYPE_BY_EXT = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
}

SAFE_MEDIA_MIME_TYPES = frozenset(CONTENT_TYPE_BY_EXT.values())

_CART_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{24,128}$")

# Active script/markup tokens that must never appear inside uploaded image headers
_POLYGLOT_MARKERS = (
    b"<script",
    b"<svg",
    b"<!doctype html",
    b"<html",
    b"<?php",
    b"javascript:",
    b"onload=",
    b"onerror=",
)


def is_valid_cart_session_token(token: Optional[str]) -> bool:
    """Ensure guest cart tokens are high-entropy opaque strings rather than guessable IDs."""
    if not token:
        return False
    return bool(_CART_SESSION_RE.match(token.strip()))


def validate_password_complexity(password: str) -> str:
    """Require >= 8 chars with at least one uppercase, one lowercase, and one digit."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not any(ch.isupper() for ch in password):
        raise ValueError("Password must contain at least one uppercase letter.")
    if not any(ch.islower() for ch in password):
        raise ValueError("Password must contain at least one lowercase letter.")
    if not any(ch.isdigit() for ch in password):
        raise ValueError("Password must contain at least one number.")
    return password


def validate_and_sniff_image(raw_bytes: bytes, declared_ext: str) -> str:
    """
    Verify uploaded image bytes against real binary file signatures and reject polyglot
    HTML/SVG/script payloads regardless of client-supplied Content-Type or filename.
    Returns the canonical server-determined MIME type.
    """
    ext = declared_ext.lower().strip()
    if ext not in CONTENT_TYPE_BY_EXT:
        raise BadRequestError(detail="Only image files (jpg, png, webp, gif) are permitted.")

    head_lower = raw_bytes[:4096].lower()
    if any(marker in head_lower for marker in _POLYGLOT_MARKERS):
        raise BadRequestError(detail="Uploaded file contains disallowed active script or markup.")

    detected_mime: Optional[str] = None
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        detected_mime = "image/png"
    elif raw_bytes.startswith(b"\xff\xd8\xff"):
        detected_mime = "image/jpeg"
    elif raw_bytes.startswith(b"GIF87a") or raw_bytes.startswith(b"GIF89a"):
        detected_mime = "image/gif"
    elif len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        detected_mime = "image/webp"

    if not detected_mime:
        raise BadRequestError(
            detail="Invalid or corrupted image binary signature. Upload a genuine PNG, JPG, GIF, or WEBP file."
        )

    expected_mime = CONTENT_TYPE_BY_EXT[ext]
    if detected_mime != expected_mime:
        raise BadRequestError(
            detail=f"File extension '.{ext}' does not match detected image format '{detected_mime}'."
        )

    return detected_mime


def validate_safe_media_url(url: Optional[str]) -> Optional[str]:
    """
    Restrict stored media/logo URLs to safe relative media paths or external https:// URLs,
    blocking XSS schemes (javascript:, data:, vbscript:) and cloud-metadata / private-IP SSRF targets.
    """
    if url is None:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None

    # Permit internal media endpoints & bundled frontend assets only
    if cleaned.startswith(("/api/v1/media/", "/uploads/", "assets/")):
        if ".." in cleaned or "\\" in cleaned:
            raise ValueError("Invalid relative media path.")
        return cleaned

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    settings = get_settings()

    if scheme == "http" and not settings.is_production:
        hostname = (parsed.hostname or "").lower()
        if hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("External URLs must use https:// (http:// is allowed only for localhost in dev).")
        return cleaned

    if scheme != "https" or not parsed.netloc or not parsed.hostname:
        raise ValueError("Media URL must start with https:// or be an uploaded /api/v1/media/ path.")

    hostname = parsed.hostname.lower().strip()
    if hostname in ("localhost", "metadata.google.internal", "169.254.169.254"):
        raise ValueError("Disallowed internal or metadata host in URL.")

    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None

    if ip_obj is not None and (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
    ):
        raise ValueError("Private or internal IP addresses are not permitted in URLs.")

    return cleaned


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection characters (=, +, -, @, tab, CR)."""
    text = "" if value is None else str(value)
    stripped = text.lstrip(" ")
    if stripped and stripped[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text
