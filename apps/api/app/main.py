import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import setup_logging
from app.core.security_middleware import (
    CsrfOriginMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.validation import CONTENT_TYPE_BY_EXT
from app.observability.middleware import ObservabilityMiddleware
from app.tenants.middleware import TenantResolutionMiddleware

settings = get_settings()
settings.validate_runtime_security()
setup_logging()

show_docs = (not settings.is_production) or settings.EXPOSE_API_DOCS

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="0.1.0",
    docs_url="/docs" if show_docs else None,
    redoc_url="/redoc" if show_docs else None,
    openapi_url="/openapi.json" if show_docs else None,
)

# 1. Error handlers
register_error_handlers(app)

# Note: Starlette executes middleware in reverse registration order (last added = outermost).
# 2. Inner tenant resolution -> observability -> rate limit -> CSRF -> CORS -> outermost security headers
app.add_middleware(TenantResolutionMiddleware)
app.add_middleware(ObservabilityMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(CsrfOriginMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Tenant-Slug",
        "X-Tenant-Domain",
        "X-Cart-Session",
        "X-Order-Token",
        "X-AI-Session",
        "X-Requested-With",
        "X-Request-Id",
    ],
    expose_headers=[
        "X-Request-Id",
        "X-Process-Time",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "Retry-After",
    ],
)
app.add_middleware(SecurityHeadersMiddleware)


# Health check endpoint
@app.get("/health", tags=["System"])
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": settings.ENVIRONMENT,
    }


# Legacy static file serving for /uploads with path-traversal protection and CORB-safe 404 headers
os.makedirs(settings.LOCAL_STORAGE_PATH, exist_ok=True)


@app.get("/uploads/{file_path:path}", tags=["Media"])
async def serve_legacy_upload(file_path: str):
    base_dir = Path(settings.LOCAL_STORAGE_PATH).resolve()
    target = (base_dir / file_path).resolve()
    if not target.is_relative_to(base_dir) or not target.is_file():
        return Response(
            content="Image not found",
            status_code=404,
            media_type="text/plain",
            headers={
                "Cross-Origin-Resource-Policy": "cross-origin",
                "Cache-Control": "no-store",
            },
        )
    ext = target.suffix.lstrip(".").lower()
    mime = CONTENT_TYPE_BY_EXT.get(ext, "application/octet-stream")
    return Response(
        content=target.read_bytes(),
        media_type=mime,
        headers={
            "Cross-Origin-Resource-Policy": "cross-origin",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=86400",
        },
    )


# Mount API V1 routes
app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
