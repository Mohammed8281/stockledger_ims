from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class DomainError(APIException):
    """Base exception for business-rule violations."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "The request violates a business rule."
    default_code = "domain_error"


class InsufficientStockError(DomainError):
    """Raised when a movement would cause negative stock and tenant forbids it."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Insufficient stock for this movement."
    default_code = "insufficient_stock"


class InvalidTokenError(DomainError):
    """Raised when an invite token is missing, invalid, expired, or used."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Invalid or expired invite token."
    default_code = "invalid_invite_token"


def _extract_error_message(data, fallback: str) -> str:
    if isinstance(data, str):
        return data
    if isinstance(data, list) and data:
        return _extract_error_message(data[0], fallback)
    if isinstance(data, dict):
        if "detail" in data:
            return _extract_error_message(data["detail"], fallback)
        if "non_field_errors" in data:
            return _extract_error_message(data["non_field_errors"], fallback)
        for key, value in data.items():
            msg = _extract_error_message(value, "")
            if msg:
                return f"{key}: {msg}"
    return fallback


def _default_code_for_status(status_code: int) -> str:
    mapping = {
        400: "validation_error",
        401: "authentication_failed",
        403: "permission_denied",
        404: "not_found",
        405: "method_not_allowed",
        409: "conflict",
        429: "rate_limited",
    }
    return mapping.get(status_code, "server_error")


def custom_exception_handler(exc, context):
    """Wrap all DRF error responses in a consistent { error: { code, message, details } } shape."""
    if isinstance(exc, DjangoValidationError):
        exc = DomainError(detail=exc.message_dict if hasattr(exc, "message_dict") else exc.messages)

    response = exception_handler(exc, context)
    if response is None:
        return None

    raw_data = response.data
    code = getattr(exc, "default_code", None)
    if hasattr(exc, "get_codes"):
        exc_codes = exc.get_codes()
        if isinstance(exc_codes, str):
            code = exc_codes
    if not code or code == "error":
        code = _default_code_for_status(response.status_code)

    message = _extract_error_message(raw_data, "An error occurred while processing the request.")
    details = raw_data if isinstance(raw_data, (dict, list)) else {"detail": raw_data}

    response.data = {
        "error": {
            "code": code,
            "message": message,
            "details": details,
        }
    }
    return response
