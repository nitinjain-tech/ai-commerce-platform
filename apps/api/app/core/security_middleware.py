from typing import Optional
from urllib.parse import urlparse

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter

settings = get_settings()

SENSITIVE_PATH_PREFIXES = (
    "/api/v1/auth",
    "/api/v1/admin",
    "/api/v1/customer",
    "/api/v1/platform",
)

# Endpoint policies: (method_or_any, path_prefix, limit, window_seconds, bucket_name)
RATE_POLICIES = (
    ("POST", "/api/v1/auth/login", 15, 60, "auth_login"),
    ("POST", "/api/v1/auth/register", 8, 60, "auth_register"),
    ("POST", "/api/v1/auth/refresh", 30, 60, "auth_refresh"),
    ("POST", "/api/v1/storefront/checkout", 12, 60, "storefront_checkout"),
    ("GET", "/api/v1/storefront/orders/", 20, 60, "storefront_order_lookup"),
    ("GET", "/api/v1/catalog/search", 60, 60, "catalog_semantic_search"),
    ("POST", "/api/v1/storefront/ai/chat", 15, 60, "storefront_ai_chat"),
    ("POST", "/api/v1/admin/", 40, 60, "admin_mutations"),
)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _extract_origin(header_val: Optional[str] = None) -> Optional[str]:
    if not header_val:
        return None
    parsed = urlparse(header_val.strip())
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attaches defense-in-depth HTTP security headers to all API responses."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )

        if settings.is_production or request.url.scheme == "https":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )

        path = request.url.path
        if path.startswith("/api/v1/media") or path.startswith("/uploads"):
            response.headers.setdefault("Cross-Origin-Resource-Policy", "cross-origin")
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'none'; sandbox;",
            )
        else:
            response.headers.setdefault("Cross-Origin-Resource-Policy", "same-site")

        if any(path.startswith(prefix) for prefix in SENSITIVE_PATH_PREFIXES):
            response.headers["Cache-Control"] = "no-store, private"
            response.headers["Pragma"] = "no-cache"

        return response


class CsrfOriginMiddleware(BaseHTTPMiddleware):
    """
    Validates Origin / Referer on cookie-authenticated endpoints (/auth/refresh, /auth/logout)
    so cross-site forged POSTs from untrusted origins are rejected even with SameSite=None cookies.
    """

    COOKIE_AUTH_PATHS = ("/api/v1/auth/refresh", "/api/v1/auth/logout")

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method == "POST" and request.url.path in self.COOKIE_AUTH_PATHS:
            origin = _extract_origin(request.headers.get("origin"))
            referer_origin = _extract_origin(request.headers.get("referer"))
            candidate = origin or referer_origin

            allowed_origins = {o.strip().lower().rstrip("/") for o in settings.CORS_ORIGINS if o.strip()}
            req_host = (request.headers.get("host") or "").lower().strip()
            if req_host:
                allowed_origins.add(f"http://{req_host}")
                allowed_origins.add(f"https://{req_host}")

            if candidate and candidate not in allowed_origins:
                return JSONResponse(
                    status_code=403,
                    content={
                        "type": "about:blank",
                        "title": "Forbidden",
                        "status": 403,
                        "detail": "Cross-site origin rejected for cookie authentication.",
                        "instance": str(request.url.path),
                    },
                )

            sec_fetch_site = (request.headers.get("sec-fetch-site") or "").lower()
            if sec_fetch_site == "cross-site" and not candidate:
                return JSONResponse(
                    status_code=403,
                    content={
                        "type": "about:blank",
                        "title": "Forbidden",
                        "status": 403,
                        "detail": "Missing Origin header on cross-site cookie request.",
                        "instance": str(request.url.path),
                    },
                )

            # In production browsers, also accept requests if Origin matched; require custom header when sent via fetch
            if settings.is_production and candidate is None:
                # Direct browser form posts send no Origin only in rare cases; require X-Requested-With or known client
                sec_mode = (request.headers.get("sec-fetch-mode") or "").lower()
                if sec_mode == "no-cors" or sec_fetch_site == "cross-site":
                    return JSONResponse(
                        status_code=403,
                        content={
                            "type": "about:blank",
                            "title": "Forbidden",
                            "status": 403,
                            "detail": "CSRF check failed.",
                            "instance": str(request.url.path),
                        },
                    )

        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-IP sliding window throttling for auth, checkout, order lookup, and mutations."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not settings.RATE_LIMIT_ENABLED or request.url.path == "/health":
            return await call_next(request)

        method = request.method.upper()
        if method == "OPTIONS":
            return await call_next(request)

        path = request.url.path
        client_ip = _extract_client_ip(request)

        bucket_name = "api_general"
        limit = 240
        window = 60

        for p_method, p_prefix, p_limit, p_window, p_bucket in RATE_POLICIES:
            if (p_method == "*" or p_method == method) and path.startswith(p_prefix):
                bucket_name = p_bucket
                limit = p_limit
                window = p_window
                break

        # Stricter rate limits on AI endpoints (admin & future storefront AI)
        if "/ai/" in path or path.endswith("/ai"):
            if method == "POST":
                bucket_name = "ai_generate"
                limit = 20
                window = 60
            else:
                bucket_name = "ai_read"
                limit = 60
                window = 60

        allowed, remaining, retry_after = await rate_limiter.check_and_record(
            f"{bucket_name}:{client_ip}", limit=limit, window_seconds=window
        )
        if not allowed:
            return JSONResponse(
                status_code=429,
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
                content={
                    "type": "about:blank",
                    "title": "Too Many Requests",
                    "status": 429,
                    "detail": f"Rate limit exceeded. Try again in {retry_after} second(s).",
                    "instance": str(path),
                },
            )

        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(limit))
        response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
        return response
