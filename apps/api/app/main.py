import os
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import setup_logging
from app.core.security_middleware import (
    CsrfOriginMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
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


# Static file serving for uploaded media assets
os.makedirs(settings.LOCAL_STORAGE_PATH, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.LOCAL_STORAGE_PATH), name="uploads")

# Mount API V1 routes
app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
