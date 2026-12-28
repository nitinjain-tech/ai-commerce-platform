"""Typed exceptions for the vendor-agnostic AI runtime."""


class AIError(Exception):
    """Base exception for all AI runtime failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "ai_error",
        retryable: bool = False,
        status_code: int | None = None,
    ) -> None:
        self.message = message
        self.code = code
        self.retryable = retryable
        self.status_code = status_code
        super().__init__(message)


class AIProviderError(AIError):
    """Upstream provider returned an error response."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        retryable: bool = False,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message, code=code, retryable=retryable, status_code=status_code)


class AITimeoutError(AIProviderError):
    """Upstream provider timed out."""

    def __init__(self, message: str = "AI provider request timed out.") -> None:
        super().__init__(message, code="timeout", retryable=True, status_code=504)


class AIRateLimitError(AIProviderError):
    """Upstream provider rate limit hit (HTTP 429)."""

    def __init__(self, message: str = "AI provider rate limit exceeded.") -> None:
        super().__init__(message, code="rate_limited", retryable=True, status_code=429)


class AIAuthError(AIProviderError):
    """Upstream provider credentials are missing or rejected."""

    def __init__(self, message: str = "AI provider authentication failed.") -> None:
        super().__init__(message, code="auth_error", retryable=False, status_code=401)


class AIValidationError(AIError):
    """Model response failed JSON parsing or Pydantic schema validation."""

    def __init__(self, message: str = "AI response failed schema validation.") -> None:
        super().__init__(message, code="schema_validation_error", retryable=False)


class AIModelNotAllowedError(AIError):
    """Requested provider/model is missing or disabled in platform allowlist."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="model_not_allowed", retryable=False)


class AIQuotaExceededError(AIError):
    """Tenant exhausted its monthly token budget."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="quota_exceeded", retryable=False)


class AINotEnabledError(AIError):
    """AI is disabled globally, by plan tier, or by tenant flag."""

    def __init__(self, message: str, *, code: str = "ai_not_enabled") -> None:
        super().__init__(message, code=code, retryable=False)
