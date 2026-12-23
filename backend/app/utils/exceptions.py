from typing import Optional


class AppError(Exception):
    """Base application error with safe client-facing message and HTTP status."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 500,
        error_code: str = "INTERNAL_ERROR",
        detail: Optional[str] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        super().__init__(detail or message)
        self.user_message = message
        self.status_code = status_code
        self.error_code = error_code
        self.headers = dict(headers) if headers else None


class AuthenticationError(AppError):
    def __init__(self, message: str = "Authentication failed", detail: Optional[str] = None) -> None:
        super().__init__(message, status_code=401, error_code="UNAUTHORIZED", detail=detail)


class AuthorizationError(AppError):
    def __init__(self, message: str = "Access denied", detail: Optional[str] = None) -> None:
        super().__init__(message, status_code=403, error_code="FORBIDDEN", detail=detail)


class ValidationError(AppError):
    def __init__(self, message: str = "Invalid input", detail: Optional[str] = None) -> None:
        super().__init__(message, status_code=400, error_code="VALIDATION_ERROR", detail=detail)


class PayloadTooLargeError(AppError):
    def __init__(
        self,
        message: str = "Uploaded file exceeds maximum allowed size.",
        detail: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=413, error_code="PAYLOAD_TOO_LARGE", detail=detail)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found", detail: Optional[str] = None) -> None:
        super().__init__(message, status_code=404, error_code="NOT_FOUND", detail=detail)


class ConflictError(AppError):
    def __init__(
        self,
        message: str = "Resource conflict",
        *,
        error_code: str = "CONFLICT",
        detail: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=409, error_code=error_code, detail=detail)


class RateLimitError(AppError):
    def __init__(
        self,
        message: str = "Too many requests. Please try again later.",
        detail: Optional[str] = None,
        retry_after: Optional[int] = None,
    ) -> None:
        headers = {"Retry-After": str(max(1, int(retry_after)))} if retry_after is not None else None
        super().__init__(
            message,
            status_code=429,
            error_code="RATE_LIMITED",
            detail=detail,
            headers=headers,
        )


class AIServiceError(AppError):
    def __init__(
        self,
        message: str = "AI service is temporarily unavailable. Please try again shortly.",
        *,
        status_code: int = 503,
        error_code: str = "AI_SERVICE_UNAVAILABLE",
        detail: Optional[str] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_code=error_code,
            detail=detail,
            headers=headers,
        )


class OCRServiceError(AppError):
    def __init__(
        self,
        message: str = "Unable to extract readable text from the uploaded document.",
        *,
        status_code: int = 422,
        error_code: str = "OCR_EXTRACTION_FAILED",
        detail: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=status_code, error_code=error_code, detail=detail)


class StorageError(AppError):
    def __init__(
        self,
        message: str = "Failed to store or retrieve file.",
        *,
        status_code: int = 500,
        error_code: str = "STORAGE_ERROR",
        detail: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=status_code, error_code=error_code, detail=detail)


class DatabaseError(AppError):
    def __init__(
        self,
        message: str = "Database service is temporarily unavailable.",
        *,
        status_code: int = 503,
        error_code: str = "DATABASE_ERROR",
        detail: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=status_code, error_code=error_code, detail=detail)
