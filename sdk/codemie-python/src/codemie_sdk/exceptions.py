"""Custom exceptions for the CodeMie SDK."""

import math
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any, List, Optional

import requests

if TYPE_CHECKING:
    from codemie_sdk.models.workflow_validation import (
        ContractCoverage,
        ContractIssue,
    )


class CodeMieError(Exception):
    """Base exception for all CodeMie SDK errors."""

    pass


class ApiError(CodeMieError):
    """Exception raised for API errors."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response: dict | None = None,
    ):
        """Initialize API error.

        Args:
            message: Error message
            status_code: HTTP status code if applicable
            response: Raw API response if available
        """
        self.status_code = status_code
        self.response = response
        super().__init__(message)


class NotFoundError(ApiError):
    """Exception raised when a resource is not found."""

    def __init__(self, resource_type: str, resource_id: str):
        """Initialize not found error.

        Args:
            resource_type: Type of resource that was not found (e.g., "Integration")
            resource_id: ID or identifier of the resource
        """
        super().__init__(
            message=f"{resource_type} with {resource_id} not found", status_code=404
        )


class SseNetworkError(CodeMieError):
    """The SSE connection failed, timed out or was cut before the stream ended."""


class SseStreamError(ApiError):
    """The server refused to open an SSE stream; ``status_code`` holds the HTTP status."""


class SseAuthenticationError(SseStreamError):
    """The stream was refused with 401."""


class SseForbiddenError(SseStreamError):
    """The stream was refused with 403."""


class SseNotFoundError(SseStreamError):
    """The stream was refused with 404; it is not a ``NotFoundError``."""


POLICY_LABEL = "toolkit-management policy"


class ToolkitNotApprovedError(requests.HTTPError):
    """Raised when a save is refused because a toolkit or tool is not approved.

    Subclasses ``requests.HTTPError`` so existing ``except requests.HTTPError``
    handlers keep working.
    """

    policy = POLICY_LABEL

    def __init__(
        self,
        message: str,
        toolkit: str | None = None,
        tool: str | None = None,
        response: requests.Response | None = None,
    ):
        """Initialize the error.

        Args:
            message: Verbatim server message
            toolkit: Refused toolkit name
            tool: Refused tool name (None for toolkit-level refusals)
            response: Original HTTP response
        """
        self.message = message
        self.toolkit = toolkit
        self.tool = tool
        self.status_code = response.status_code if response is not None else 400
        target = (
            f"tool '{tool}' in toolkit '{toolkit}'" if tool else f"toolkit '{toolkit}'"
        )
        super().__init__(
            f"{message} ({target}; refused by {self.policy})", response=response
        )


class HostedAppError(ApiError, requests.HTTPError):
    """Base error of the hosted application operations.

    It is also a ``requests.HTTPError``, so an ``except requests.HTTPError`` handler keeps
    working and still reads ``e.response.status_code``. Errors raised before anything is sent
    (a malformed key, an unsupported artifact, a wait that ran out of time) have no response.

    Attributes:
        code: Backend error code, e.g. ``REVISION_CONFLICT``
        status_code: HTTP status of the answer
        details: The ``error.details`` object of the answer
        body: The whole parsed answer, or its text when it is not JSON
        response: The ``requests.Response`` of the failed request
        retry_after: Seconds to wait before retrying, from ``Retry-After``
        idempotency_key: Idempotency-Key the failed write sent
        if_match: If-Match the failed write sent
        upload_handle: Position of a partial upload, so the caller can continue it
    """

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
        body: Any = None,
        response: requests.Response | None = None,
        retry_after: int | None = None,
        idempotency_key: str | None = None,
        if_match: str | None = None,
        upload_handle: Any = None,
    ):
        """Initialize a hosted error; every argument but the message is optional."""
        if status_code is None and response is not None:
            status_code = response.status_code
        # Called by name: a not-found subclass also extends NotFoundError, whose
        # constructor takes a resource type and id instead.
        ApiError.__init__(self, message, status_code=status_code)
        # requests.RequestException.__init__, reached from ApiError, resets these two.
        self.response = response
        self.request = getattr(response, "request", None)
        self.code = code
        self.details = details
        self.body = body
        self.retry_after = retry_after
        self.idempotency_key = idempotency_key
        self.if_match = if_match
        self.upload_handle = upload_handle


class HostedAppNotFoundError(HostedAppError, NotFoundError):
    """The application, or a part of it, does not exist or is not visible to the caller."""


class RevisionConflictError(HostedAppError):
    """The If-Match sent is not the current revision; read the item again."""


class RevisionRequiredError(HostedAppError):
    """The write needs an If-Match."""


class IdempotencyConflictError(HostedAppError):
    """The Idempotency-Key was used for another request, or it expired."""


class InvalidRequestError(HostedAppError):
    """The request was refused as malformed.

    Attributes:
        fields: The offending fields from ``details.fields``; empty when none were given
    """

    def __init__(self, message: str, **kwargs: Any):
        """Initialize the error; takes the keyword arguments of ``HostedAppError``."""
        super().__init__(message, **kwargs)
        fields = (self.details or {}).get("fields")
        self.fields: list[Any] = fields if isinstance(fields, list) else []


class FeatureDisabledError(HostedAppError):
    """Hosted applications are turned off on this platform."""


class AccountNotSupportedError(HostedAppError):
    """The account of the caller cannot use hosted applications."""


class AuthenticationRequiredError(HostedAppError):
    """The request needs a signed-in caller."""


class VersionStateError(HostedAppError):
    """The version is in a state that does not allow this change."""


class UploadTooLargeError(HostedAppError):
    """The artifact is over the size limit; also raised before any upload."""


class UnsupportedArtifactError(HostedAppError):
    """The artifact is not of a supported type; raised before any upload."""


class RequestRejectedError(HostedAppError):
    """The request was rejected before it was handled (CSRF or media type)."""


class ServiceBusyError(HostedAppError):
    """The service is busy (429, or 503 with ``Retry-After``); see ``retry_after``."""


class ServiceUnavailableError(HostedAppError):
    """The service answered 503 without a usable ``Retry-After``; not retried by the SDK.

    Not a ``ServiceBusyError``: nothing tells when to try again.
    """


class ValidationTimeoutError(HostedAppError):
    """Waiting for the validation of a version ran out of time."""


class NotManagerError(HostedAppNotFoundError):
    """The caller does not manage the application, so it cannot change or download it."""


class VersionNotDownloadableError(HostedAppNotFoundError):
    """The version has no artifact that can be downloaded."""


class NoLiveVersionError(HostedAppNotFoundError):
    """The application has no live version."""


class OriginalMissingError(HostedAppError):
    """The original artifact of the version is missing from storage.

    A server failure (503), not a not-found: the application and its version exist.
    """


_HOSTED_ERRORS_BY_CODE: dict[str, type[HostedAppError]] = {
    "REVISION_CONFLICT": RevisionConflictError,
    "PRECONDITION_REQUIRED": RevisionRequiredError,
    "IDEMPOTENCY_CONFLICT": IdempotencyConflictError,
    "IDEMPOTENCY_EXPIRED": IdempotencyConflictError,
    "INVALID_REQUEST": InvalidRequestError,
    "INVALID_IDEMPOTENCY_KEY": InvalidRequestError,
    "FEATURE_DISABLED": FeatureDisabledError,
    "ACCOUNT_NOT_SUPPORTED": AccountNotSupportedError,
    "AUTHENTICATION_REQUIRED": AuthenticationRequiredError,
    "NOT_FOUND": HostedAppNotFoundError,
    "NO_LIVE_VERSION": NoLiveVersionError,
    "VERSION_NOT_DOWNLOADABLE": VersionNotDownloadableError,
    "ORIGINAL_MISSING": OriginalMissingError,
    "VALIDATION_IMMUTABLE": VersionStateError,
    "UPLOAD_TOO_LARGE": UploadTooLargeError,
    "COVER_TOO_LARGE": UploadTooLargeError,
    "CSRF_REJECTED": RequestRejectedError,
    "UNSUPPORTED_MEDIA_TYPE": RequestRejectedError,
}


def _read_body(response: requests.Response) -> Any:
    """The parsed JSON answer, else its text, else ``None``."""
    try:
        return response.json()
    except ValueError:
        text = getattr(response, "text", None)
        return text if isinstance(text, str) and text else None


def _retry_after(response: requests.Response) -> int | None:
    """Seconds from ``Retry-After``, given as seconds or as an HTTP date; ``None`` if unusable."""
    value = (getattr(response, "headers", None) or {}).get("Retry-After")
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    if value.isdigit():
        return int(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0, math.ceil((when - datetime.now(timezone.utc)).total_seconds()))


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def hosted_error_from(
    response: requests.Response,
    *,
    idempotency_key: str | None = None,
    if_match: str | None = None,
) -> HostedAppError:
    """Turn a failed hosted answer into the matching hosted error.

    The backend answers ``{"error": {"message", "details": {"code", ...}}}``. The error class
    comes from the code first, then from the status (404 is not found, 429 and 503 with ``Retry-After`` are busy, 503 without it is unavailable),
    else it is a plain ``HostedAppError`` that still carries the code.

    Args:
        response: The failed response
        idempotency_key: Idempotency-Key the request sent, if any
        if_match: If-Match the request sent, if any

    Returns:
        The hosted error; the caller raises it
    """
    body = _read_body(response)
    envelope = body.get("error") if isinstance(body, dict) else None
    envelope = envelope if isinstance(envelope, dict) else {}
    details = envelope.get("details")
    details = details if isinstance(details, dict) else None
    code = _text((details or {}).get("code"))
    status_code = response.status_code
    top = body if isinstance(body, dict) else {}
    message = (
        _text(envelope.get("message"))
        or _text(top.get("message"))
        or _text(top.get("detail"))
        or f"Hosted application request failed with status {status_code}"
    )

    retry_after = _retry_after(response)
    error_class = _HOSTED_ERRORS_BY_CODE.get(code) if code else None
    if error_class is None:
        if status_code == 404:
            error_class = HostedAppNotFoundError
        elif status_code == 429 or (status_code == 503 and retry_after is not None):
            error_class = ServiceBusyError
        elif status_code == 503:
            error_class = ServiceUnavailableError
        else:
            error_class = HostedAppError
    return error_class(
        message,
        code=code,
        status_code=status_code,
        details=details,
        body=body,
        response=response,
        retry_after=retry_after,
        idempotency_key=idempotency_key,
        if_match=if_match,
    )


class ContractValidationError(requests.HTTPError):
    """A workflow save or dry-run was rejected by contract validation.

    Raised only for an HTTP 400 whose ``error.details.error_type`` is
    ``contract_validation``. The original ``requests.HTTPError`` is the
    ``__cause__``. Issue text comes from the workflow author: escape it
    before rendering it as HTML.
    """

    def __init__(
        self,
        message: str,
        *,
        errors: "List[ContractIssue]",
        warnings: "List[ContractIssue]",
        coverage: "Optional[ContractCoverage]" = None,
        warnings_truncated: int = 0,
        response: Any = None,
    ):
        super().__init__(message, response=response)
        self.errors = errors
        self.warnings = warnings
        self.coverage = coverage
        self.warnings_truncated = warnings_truncated

    def __reduce__(self) -> Any:
        # The keyword-only arguments defeat the default exception pickling,
        # which calls ``cls(*args)``. The HTTP response is not carried over.
        return (
            _rebuild_contract_validation_error,
            (
                type(self),
                self.args[0] if self.args else "",
                self.errors,
                self.warnings,
                self.coverage,
                self.warnings_truncated,
            ),
        )


def _rebuild_contract_validation_error(
    cls: Any,
    message: str,
    errors: "List[ContractIssue]",
    warnings: "List[ContractIssue]",
    coverage: "Optional[ContractCoverage]",
    warnings_truncated: int,
) -> ContractValidationError:
    return cls(
        message,
        errors=errors,
        warnings=warnings,
        coverage=coverage,
        warnings_truncated=warnings_truncated,
    )
