# Copyright 2026 EPAM Systems, Inc. ("EPAM")
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Hosted application service for the CodeMie SDK.

Wraps the management API under ``/v1/hosted-applications``. Changes to an existing
application or version carry the ``etag`` of the item as ``If-Match``; read it from the
latest answer. Metadata, delete and version changes may leave it out: the service then
reads the current one first. Every change also carries an ``Idempotency-Key``: pass one to
repeat a request safely, or leave it out to get a fresh key per call. A failed call raises a
``HostedAppError`` (also a ``requests.HTTPError``) with the backend code and the key and
If-Match the change sent.
"""

import hashlib
import os
import re
import time
from os import PathLike
from typing import Any, BinaryIO, Callable, Literal
from urllib.parse import quote, unquote
from uuid import uuid4

import requests

from ..exceptions import (
    HostedAppError,
    HostedAppNotFoundError,
    InvalidRequestError,
    NoLiveVersionError,
    NotManagerError,
    ServiceBusyError,
    UnsupportedArtifactError,
    UploadTooLargeError,
    ValidationTimeoutError,
    VersionNotDownloadableError,
    hosted_error_from,
)
from ..models.hosted_application import (
    HostedApplication,
    HostedApplicationCapabilities,
    HostedApplicationDeletion,
    HostedApplicationDeletionStatus,
    HostedApplicationDownload,
    HostedApplicationLaunch,
    HostedApplicationList,
    HostedApplicationSharableUsers,
    HostedApplicationSharedWith,
    HostedApplicationShareLink,
    HostedApplicationShareLinkTarget,
    HostedApplicationUploadHandle,
    HostedApplicationUploadReceipt,
    HostedApplicationUploadResult,
    HostedApplicationUsage,
    HostedApplicationValidationOutcome,
    HostedApplicationValidationReport,
    HostedApplicationVersion,
    HostedApplicationVersionList,
    HostedApplicationVersionQueued,
    HostedApplicationVersionStart,
    HostedApplicationWorkspaceSend,
)
from ..utils import ApiRequestHandler, TokenSource

_BASE = "/v1/hosted-applications"
_ADMIN_BASE = "/v1/admin/hosted-applications"
_IF_MATCH = "If-Match"
_IF_NONE_MATCH = "If-None-Match"
_IDEMPOTENCY_KEY = "Idempotency-Key"
_UPLOAD_GENERATION = "X-Upload-Generation"
_CLIENT_MARKER = "X-CodeMie-Client"
_KEY_RULE = re.compile(r"[A-Za-z0-9._:-]{16,128}")
_HASH_CHUNK = 64 * 1024
_POLL_REQUEST_CAP = 30.0
_ERROR_BODY_CAP = 64 * 1024
_MAX_VALIDATION_RETRIES = 3
# Catalog filters of the ``mine`` scope, as the backend accepts them.
_SHARING_MODES = ("private", "people", "project")
_PUBLICATION_STATUSES = ("draft", "published", "unpublished")

# Validation failure codes the backend retries by itself, up to three times.
RETRYABLE_VALIDATION_CODES: frozenset[str] = frozenset(
    {
        "VALIDATION_UNAVAILABLE",
        "STORAGE_UNAVAILABLE",
        "STORAGE_LIMIT",
        "STORAGE_IMMUTABLE",
        "WRITER_ACTIVE",
        "UPLOAD_SIZE_MISMATCH",
        "CONTENT_UNAVAILABLE",
        "SERVICE_BUSY",
    }
)


def _resolve_idempotency_key(key: str | None) -> str:
    """The caller's key once it passes the key rule, or a fresh UUID4 when there is none.

    A malformed key raises ``InvalidRequestError`` (code ``INVALID_IDEMPOTENCY_KEY``), so
    nothing is sent.
    """
    if key is None:
        return str(uuid4())
    if not isinstance(key, str) or not _KEY_RULE.fullmatch(key):
        raise InvalidRequestError(
            "Idempotency-Key must be 16 to 128 characters of letters, digits and ._:-",
            code="INVALID_IDEMPOTENCY_KEY",
        )
    return key


def _require_if_match_with_key(
    idempotency_key: str | None, if_match: str | None
) -> None:
    """Refuse a caller's key without an If-Match on a change that reads the revision.

    The platform ties a key to the If-Match it came with: a repeat that reads the revision again
    sends a newer one and is refused as ``IDEMPOTENCY_CONFLICT``, so such a key would not make a
    retry safe. Raises ``InvalidRequestError`` (code ``INVALID_REQUEST``) before anything is sent.
    """
    if idempotency_key is not None and if_match is None:
        raise InvalidRequestError(
            "idempotency_key needs if_match: the platform ties a key to its If-Match, so a "
            "repeat that reads the revision again would be refused as a different change",
            code="INVALID_REQUEST",
        )


def _is_passing_read_failure(error: BaseException) -> bool:
    """True for a read worth repeating while a wait lasts.

    A busy service (429/503), a gateway error (502/504), or no answer at all (a dropped
    connection or a timeout, which ``requests`` raises as itself).
    """
    if isinstance(error, ServiceBusyError):
        return True
    if isinstance(error, HostedAppError):
        return error.status_code in (502, 504)
    return isinstance(error, (requests.ConnectionError, requests.Timeout))


def _validate_client_marker(marker: str | None) -> str | None:
    """A client marker is sent as a header value, so it must be one non-empty line."""
    if marker is None:
        return None
    if not isinstance(marker, str) or not marker or "\r" in marker or "\n" in marker:
        raise ValueError("client_marker must be a non-empty string without CR or LF")
    return marker


def _artifact_kind_of(filename: str) -> str:
    """``html`` or ``zip`` from the extension, case-insensitive; else ``UnsupportedArtifactError``."""
    extension = os.path.splitext(filename)[1].lower()
    if extension in (".html", ".htm"):
        return "html"
    if extension == ".zip":
        return "zip"
    raise UnsupportedArtifactError(
        f'Unsupported artifact "{filename}": only .html, .htm and .zip files can be hosted'
    )


def _still_validating(version: HostedApplicationVersion) -> bool:
    """True while validation runs, or failed in a way the backend retries by itself."""
    state = version.validation_state
    if state in ("queued", "validating"):
        return True
    if state != "failed":
        return False
    details = (version.job or {}).get("details") or {}
    return (
        details.get("error_code") in RETRYABLE_VALIDATION_CODES
        and (details.get("retry_count") or 0) < _MAX_VALIDATION_RETRIES
    )


def _with_upload_handle(
    error: BaseException, handle: HostedApplicationUploadHandle
) -> HostedAppError:
    """Attach the position of a partial upload to the error; a foreign error is wrapped.

    The wrapper keeps the key and If-Match a change without an answer carries (see ``_send``).
    """
    position = handle.model_copy()
    if isinstance(error, HostedAppError):
        error.upload_handle = position
        return error
    wrapped = HostedAppError(
        f"Upload failed at step {handle.step}: {error}",
        idempotency_key=getattr(error, "idempotency_key", None),
        if_match=getattr(error, "if_match", None),
        upload_handle=position,
    )
    wrapped.__cause__ = error  # also set implicitly, as it is raised inside the handler
    return wrapped


def _disposition_param(header: str, name: str) -> str | None:
    """Value of one ``name=value`` parameter of a Content-Disposition header, unquoted."""
    match = re.search(
        rf'(?:^|[;\s]){name}\s*=\s*("(?:[^"\\]|\\.)*"|[^;]*)', header, re.IGNORECASE
    )
    if match is None:
        return None
    raw = match.group(1).strip()
    if len(raw) >= 2 and raw.startswith('"') and raw.endswith('"'):
        return raw[1:-1].replace('\\"', '"')
    return raw


def _parse_content_disposition(header: str | None) -> str | None:
    """The file name a Content-Disposition header proposes, reduced to a base name.

    ``filename*`` (percent-decoded, charset and language prefix dropped) wins over ``filename``;
    a malformed escape falls back to ``filename``. Path parts split on ``/`` and ``\\``, and an
    empty name, ``.`` or ``..`` give ``None``. Never raises.
    """
    if not header:
        return None
    candidate: str | None = None
    extended = _disposition_param(header, r"filename\*")
    if extended is not None:
        first = extended.find("'")
        encoded = (
            extended[extended.find("'", first + 1) + 1 :] if first >= 0 else extended
        )
        if not re.search(r"%(?![0-9A-Fa-f]{2})", encoded):
            try:
                candidate = unquote(encoded, errors="strict")
            except UnicodeDecodeError:
                candidate = None
    if candidate is None:
        candidate = _disposition_param(header, "filename")
    if candidate is None:
        return None
    base = re.split(r"[/\\]", candidate)[-1].strip()
    return None if base in ("", ".", "..") else base


def _settle_streamed_error(response: requests.Response) -> None:
    """Keep at most 64 KiB of a refused streamed answer, then close it.

    The kept bytes become the body, so the error is built from them; a larger or non-JSON body
    is classified by its status alone.
    """
    try:
        body = next(response.iter_content(_ERROR_BODY_CAP), b"")
    except Exception:  # the status still classifies the refusal
        body = b""
    finally:
        response.close()  # before the body is marked as read, so the connection is dropped
    response._content = body
    response._content_consumed = True


def _manages_app(app: HostedApplication) -> bool:
    """True when the caller manages the application: only managers get its ``etag``."""
    return isinstance(app.etag, str) and bool(app.etag)


def _can_write(app: HostedApplication) -> bool:
    """True when the caller's abilities on the application include ``write``."""
    return "write" in (app.user_abilities or [])


class HostedApplicationService:
    """Service for hosted static applications: upload, share and open.

    Every change sends an idempotency key. Without an ``idempotency_key`` argument the service
    generates a fresh one per call, so a retry after a timeout is not protected from running twice
    (for example, a second application is created). A caller that retries must generate one key
    and pass the same value on every attempt. Changes to an existing application or version read
    its ``etag`` when ``if_match`` is left out, which gives no lost-update protection; as the
    platform ties a key to the If-Match it came with, those changes need ``if_match`` with
    ``idempotency_key`` (otherwise ``InvalidRequestError``, nothing sent). A failed change exposes
    the key and If-Match it sent as ``idempotency_key`` and ``if_match``: on the hosted error, or,
    when no answer came, on the ``requests`` exception itself.
    """

    def __init__(
        self,
        api_domain: str,
        token: TokenSource,
        verify_ssl: bool = True,
        client_marker: str | None = None,
    ):
        """Initialize the hosted application service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
            client_marker: Sent as ``X-CodeMie-Client`` on every change, to name the tool
                that made it; one non-empty line

        Raises:
            ValueError: The client marker is empty or contains CR or LF
        """
        self._api_domain = api_domain.rstrip("/")
        self._verify_ssl = verify_ssl
        self._client_marker = _validate_client_marker(client_marker)
        self._api = ApiRequestHandler(self._api_domain, token, verify_ssl)

    def with_token(self, token: TokenSource) -> "HostedApplicationService":
        """Return a service for the same API that authenticates with another token.

        Args:
            token: Authentication token, for example the token of a service account

        Returns:
            A new HostedApplicationService with the same client marker; this one is left
            unchanged
        """
        return HostedApplicationService(
            self._api_domain,
            token,
            self._verify_ssl,
            client_marker=self._client_marker,
        )

    @staticmethod
    def _path(*parts: str) -> str:
        """Path under the hosted base; every part is quoted, so an id cannot leave its place.

        An empty id, ``.`` or ``..`` raises ``InvalidRequestError`` (code ``INVALID_REQUEST``):
        quoting leaves dots as they are, and the URL would resolve such a part to another route.
        """
        quoted = []
        for part in parts:
            text = str(part)
            if text in ("", ".", ".."):
                raise InvalidRequestError(
                    f'hosted application path id must not be empty, "." or "..": got {text!r}',
                    code="INVALID_REQUEST",
                )
            quoted.append(quote(text, safe=""))
        return "/".join([_BASE, *quoted])

    def _app_revision(self, app_id: str) -> Callable[[], str | None]:
        """Reads the application; gives its ``etag``, or ``None`` for a non-manager."""

        def read() -> str | None:
            app = self.get_application(app_id)
            return app.etag if _manages_app(app) else None

        return read

    def _version_revision(
        self, app_id: str, version_id: str
    ) -> Callable[[], str | None]:
        """Reads the version; gives its ``etag``.

        Versions are shown to managers only (anyone else gets a 404), and every version answer
        carries an ``etag``, in every state; so the missing one that ``_send`` reports as
        ``NotManagerError`` would come only from an answer that breaks that contract.
        """
        return lambda: self.get_version(app_id, version_id).etag

    def _send(
        self,
        method: str,
        path: str,
        response_model: Any,
        *,
        params: dict[str, Any] | None = None,
        json_data: dict[str, Any] | None = None,
        data: bytes | BinaryIO | None = None,
        content_type: str | None = None,
        if_match: str | None = None,
        if_none_match: str | None = None,
        idempotency_key: str | None = None,
        revision: Callable[[], str | None] | None = None,
        upload_generation: int | None = None,
        stream: bool = False,
        timeout: float | tuple[float, float] | None = None,
    ) -> Any:
        """The only path to the transport for this service.

        A GET is sent as it is, with ``If-None-Match`` when one is given. Any other method is a
        change: it sends exactly one Content-Type (``content_type`` for a raw body such as the
        cover image, else ``application/json``), an ``Idempotency-Key`` (the caller's once it
        passes the key rule, checked before anything is sent, or a fresh UUID4) and the If-Match
        of the caller. Without one, ``revision`` reads the current ``etag`` first; no ``etag``
        raises ``NotManagerError`` and the change is not sent. ``upload_generation`` marks the
        artifact PUT instead: ``application/octet-stream``, ``if_match`` and
        ``X-Upload-Generation``, no key. Every change carries the client marker once, when one
        is set.

        Args:
            method: HTTP method
            path: API path under the CodeMie API domain
            response_model: Model to parse the answer into, or ``requests.Response`` for the
                raw answer
            params: Query parameters
            json_data: JSON body
            data: Raw body (bytes or a binary file object, which is streamed), for the artifact
                PUT and the cover PUT
            content_type: Content-Type of a raw-body change; ``application/json`` when ``None``
            if_match: If-Match to send
            if_none_match: If-None-Match to send on a GET
            idempotency_key: Caller's Idempotency-Key
            revision: Gives the If-Match when ``if_match`` is ``None``
            upload_generation: Generation of the upload, for the artifact PUT
            stream: Leave the body of the answer unread
            timeout: Seconds to wait for the server, as for ``requests``

        Raises:
            HostedAppError: The matching subclass for a failed answer, with the key and If-Match
                the change sent, or one raised before sending (a malformed key, a key without
                If-Match on a change that reads the revision, no ``etag``)
            requests.RequestException: No answer (a dropped connection, a timeout). The change
                may have reached the platform, so a change carries the ``idempotency_key`` and
                ``if_match`` it sent on the exception, to repeat it with the same values
        """
        http_method = method.upper()
        headers: dict[str, str] = {}
        key: str | None = None
        if http_method == "GET":
            if if_none_match:
                headers[_IF_NONE_MATCH] = if_none_match
        else:
            if upload_generation is not None:
                headers["Content-Type"] = "application/octet-stream"
                headers[_UPLOAD_GENERATION] = str(upload_generation)
            else:
                key = _resolve_idempotency_key(idempotency_key)
                if revision is not None:
                    _require_if_match_with_key(idempotency_key, if_match)
                if if_match is None and revision is not None:
                    if_match = revision()
                    if not if_match:
                        raise NotManagerError(
                            "Only a manager of the application can change it",
                            idempotency_key=key,
                        )
                headers["Content-Type"] = content_type or "application/json"
                headers[_IDEMPOTENCY_KEY] = key
            if if_match is not None:
                headers[_IF_MATCH] = if_match
            if self._client_marker is not None:
                headers[_CLIENT_MARKER] = self._client_marker
        try:
            return self._api.request(
                http_method,
                path,
                response_model,
                json_data=json_data,
                params=params,
                data=data,
                extra_headers=headers,
                wrap_response=False,
                stream=stream,
                timeout=timeout,
            )
        except requests.RequestException as error:
            response = getattr(error, "response", None)
            if isinstance(error, requests.HTTPError) and response is not None:
                if stream:
                    _settle_streamed_error(response)
                raise hosted_error_from(
                    response, idempotency_key=key, if_match=if_match
                ) from error
            if http_method != "GET":
                error.idempotency_key = key
                error.if_match = if_match
            raise

    def capabilities(self) -> HostedApplicationCapabilities:
        """What the caller may do. Accounts that cannot use the feature get ``view=False``."""
        return self._send("GET", f"{_BASE}/capabilities", HostedApplicationCapabilities)

    def usage(self) -> HostedApplicationUsage:
        """Storage quota of the caller."""
        return self._send("GET", f"{_BASE}/usage", HostedApplicationUsage)

    def list_applications(
        self,
        scope: str = "mine",
        q: str = "",
        limit: int = 24,
        cursor: str | None = None,
        sort: str = "updated_desc",
        artifact_kind: str | None = None,
        version_state: str | None = None,
        created_by: str | None = None,
        project: list[str] | None = None,
        category: list[str] | None = None,
        shared: str | None = None,
        status: str | None = None,
        **filters: Any,
    ) -> HostedApplicationList:
        """List the applications the caller may open in one scope.

        Args:
            scope: mine, project, marketplace or shared
            q: Search text over name and description
            limit: Page size, 1 to 100
            cursor: ``next_cursor`` of the previous page
            sort: updated_desc, created_desc or name_asc
            artifact_kind: Only applications whose version has this artifact kind
            version_state: Only applications with a version in this validation state
            created_by: Only applications whose creator has this display name
            project: Only applications of these projects; sent as repeated keys
            category: Only applications in these categories; sent as repeated keys
            shared: mine scope only: private, people or project
            status: mine scope only: draft, published or unpublished
            **filters: Further server filters; unset values are not sent

        Raises:
            InvalidRequestError: ``shared`` or ``status`` is not one of its values; nothing
                is sent
        """
        for name, value, allowed in (
            ("shared", shared, _SHARING_MODES),
            ("status", status, _PUBLICATION_STATUSES),
        ):
            if value is not None and value not in allowed:
                raise InvalidRequestError(
                    f"{name} must be one of {', '.join(allowed)}: got {value!r}",
                    code="INVALID_REQUEST",
                    details={"fields": [name]},
                )
        params: dict[str, Any] = {
            "scope": scope,
            "q": q,
            "limit": limit,
            "sort": sort,
            **{
                key: value
                for key, value in {
                    "artifact_kind": artifact_kind,
                    "version_state": version_state,
                    "created_by": created_by,
                    "project": project,
                    "category": category,
                    "shared": shared,
                    "status": status,
                    **filters,
                }.items()
                if value is not None
            },
        }
        if cursor:
            params["cursor"] = cursor
        return self._send("GET", _BASE, HostedApplicationList, params=params)

    def get_application(self, app_id: str) -> HostedApplication:
        """Get one application."""
        return self._send("GET", self._path(app_id), HostedApplication)

    def get_thumbnail(
        self, app_id: str, if_none_match: str | None = None
    ) -> requests.Response:
        """Get the cover image of an application.

        Args:
            app_id: Application id
            if_none_match: ``ETag`` of an earlier answer, quotes included. When it still
                matches, the platform answers 304 with no body

        Returns the raw response: the image bytes, an empty 304 answer when
        ``if_none_match`` matches the current cover, or an empty 204 answer when the
        application has no cover.
        """
        return self._send(
            "GET",
            self._path(app_id, "thumbnail"),
            requests.Response,
            if_none_match=if_none_match,
        )

    def upload_cover(
        self,
        app_id: str,
        content: bytes,
        content_type: Literal["image/png", "image/jpeg", "image/webp"],
        if_match: str,
        idempotency_key: str | None = None,
    ) -> HostedApplication:
        """Set the cover image of an application, replacing the current one.

        Args:
            app_id: Application id
            content: The image bytes, PNG, JPEG or WebP, up to 1 MiB
            content_type: Media type of the image: ``image/png``, ``image/jpeg`` or
                ``image/webp``. The platform answers 415 to any other value, including
                ``image/jpg`` and types with parameters
            if_match: ``etag`` of the application
            idempotency_key: Key to repeat the request safely
        """
        return self._send(
            "PUT",
            self._path(app_id, "cover"),
            HostedApplication,
            data=content,
            content_type=content_type,
            if_match=if_match,
            idempotency_key=idempotency_key,
        )

    def remove_cover(
        self, app_id: str, if_match: str, idempotency_key: str | None = None
    ) -> HostedApplication:
        """Remove the uploaded cover.

        The application falls back to its bundled or automatic image.

        Args:
            app_id: Application id
            if_match: ``etag`` of the application
            idempotency_key: Key to repeat the request safely
        """
        return self._send(
            "DELETE",
            self._path(app_id, "cover"),
            HostedApplication,
            if_match=if_match,
            idempotency_key=idempotency_key,
        )

    def create_application(
        self,
        name: str,
        description: str,
        project: str,
        shared: bool = False,
        idempotency_key: str | None = None,
        categories: list[str] | None = None,
    ) -> HostedApplication:
        """Create a private application, or one shared with every member of ``project``."""
        # ``categories`` holds up to 3 category ids; an empty list is sent as given and
        # ``None`` leaves the key out of the request.
        return self._send(
            "POST",
            _BASE,
            HostedApplication,
            json_data={
                "name": name,
                "description": description,
                "project": project,
                "shared": shared,
                **({"categories": categories} if categories is not None else {}),
            },
            idempotency_key=idempotency_key,
        )

    def update_application(
        self,
        app_id: str,
        if_match: str | None = None,
        name: str | None = None,
        description: str | None = None,
        project: str | None = None,
        shared: bool | None = None,
        categories: list[str] | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplication:
        """Change the metadata of an application; only the values given are sent.

        Args:
            app_id: Application id
            if_match: ``etag`` of the application; read from the application when left out
            name: New name
            description: New description
            project: New project
            shared: New sharing with the project members
            categories: Up to 3 category ids that replace the current ones; an empty list
                clears them. A published application must keep at least one.
            idempotency_key: Key to repeat the request safely
        """
        changes = {
            "name": name,
            "description": description,
            "project": project,
            "shared": shared,
            "categories": categories,
        }
        return self._send(
            "PATCH",
            self._path(app_id),
            HostedApplication,
            json_data={
                key: value for key, value in changes.items() if value is not None
            },
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._app_revision(app_id),
        )

    def delete_application(
        self,
        app_id: str,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationDeletion:
        """Delete an application. Its files are purged afterwards; see ``deletion_status``.

        Args:
            app_id: Application id
            if_match: ``etag`` of the application; read from the application when left out
            idempotency_key: Key to repeat the request safely
        """
        return self._send(
            "DELETE",
            self._path(app_id),
            HostedApplicationDeletion,
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._app_revision(app_id),
        )

    def deletion_status(self, app_id: str) -> HostedApplicationDeletionStatus:
        """Progress of the purge of a deleted application."""
        return self._send(
            "GET",
            self._path(app_id, "deletion-status"),
            HostedApplicationDeletionStatus,
        )

    def send_workspace_artifact(
        self,
        conversation_id: str,
        mode: Literal["file", "folder"],
        paths: list[str],
        folder: str = "",
        new_app: dict[str, Any] | None = None,
        app_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationWorkspaceSend:
        """Send files of a chat workspace as a new application or as a new version of one.

        The platform reads the selected files of the caller's conversation workspace once, packs
        them (one HTML file as it is, a folder as one ZIP of the selected paths relative to the
        folder), and runs the same create, upload and complete steps as a browser upload, so every
        hosted limit and validation rule applies. Nothing goes live: the version enters validation.

        The same ``idempotency_key`` repeats the send safely: the answer names the same
        application and version, and ``content_changed`` is true when the workspace holds other
        bytes by then. Without a key the service generates a fresh one per call, so a retry is
        not protected.

        Args:
            conversation_id: Conversation that owns the workspace
            mode: ``file`` for one .html or .htm file, ``folder`` for a ZIP of the paths
            paths: Workspace paths to send; one for ``file``, every file of a folder for ``folder``
            folder: Folder the paths are relative to; empty for the workspace root
            new_app: Fields of the new application (``name``, ``description``, ``project`` and
                optionally ``shared`` and ``categories``), to create it with this send
            app_id: Application that gets the version, when ``new_app`` is left out
            idempotency_key: Key to repeat the send safely

        Raises:
            InvalidRequestError: Both or neither of ``new_app`` and ``app_id`` are given, or the
                key is malformed; nothing is sent
            HostedAppError: The platform refused the send (``WORKSPACE_SEND_INVALID``,
                ``PROJECT_ACCESS_DENIED``, a hosted limit, ...)
        """
        if (new_app is None) == (app_id is None):
            raise InvalidRequestError(
                "Send to an existing application (app_id) or a new one (new_app), not both",
                code="INVALID_REQUEST",
            )
        body: dict[str, Any] = {
            "conversation_id": conversation_id,
            "mode": mode,
            "folder": folder,
            "paths": paths,
            **({"new_app": new_app} if new_app is not None else {"app_id": app_id}),
        }
        return self._send(
            "POST",
            f"{_BASE}/workspace-sends",
            HostedApplicationWorkspaceSend,
            json_data=body,
            idempotency_key=idempotency_key,
        )

    def start_version(
        self,
        app_id: str,
        filename: str,
        artifact_kind: str,
        byte_size: int,
        if_match: str | None = None,
        sha256: str | None = None,
        routing_mode: str = "static",
        site_root_hint: str | None = None,
        entrypoint_hint: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationVersionStart:
        """Start a new version; upload its artifact next.

        The capabilities are read first, and a file the account cannot host is refused locally
        with ``UnsupportedArtifactError`` (type) or ``UploadTooLargeError`` (size) before the
        start is sent. When the account may not create (``create`` is false) the check is
        skipped and the start's own refusal (``FeatureDisabledError``,
        ``AccountNotSupportedError``, ``AuthenticationRequiredError``) is raised. Empty limits
        skip the size check; limits without the size of the type raise ``HostedAppError`` with
        code ``LIMITS_UNAVAILABLE``.

        A size or type refusal by the server at start stays ``InvalidRequestError``. The
        per-creator limit codes ``UPLOAD_CONCURRENCY_LIMIT``, ``VALIDATION_CONCURRENCY_LIMIT``,
        ``QUOTA_EXCEEDED``, ``VERSION_LIMIT`` and ``UPLOAD_EXPIRED`` surface as plain
        ``HostedAppError`` with ``.code``. A started version that is abandoned holds one of the
        creator's four upload slots until it is canceled or swept after 24 hours: use the
        ``upload_handle`` of the error to complete, reset or cancel it.

        Args:
            app_id: Application id
            filename: Name of the artifact, ``.html`` or ``.zip``
            artifact_kind: html or zip
            byte_size: Size of the artifact in bytes
            if_match: ``etag`` of the application; read from the application when left out
            sha256: Hex digest the stored bytes must match, when known
            routing_mode: static or spa_history
            site_root_hint: Folder of the site inside a ZIP
            entrypoint_hint: Entry page inside a ZIP
            idempotency_key: Key to repeat the request safely; needs ``if_match``
        """
        # The key and its If-Match are checked first, so a malformed key sends nothing, not even
        # the capabilities.
        _resolve_idempotency_key(idempotency_key)
        _require_if_match_with_key(idempotency_key, if_match)
        self._check_upload_allowed(filename, artifact_kind, byte_size)
        body: dict[str, Any] = {
            "filename": filename,
            "artifact_kind": artifact_kind,
            "byte_size": byte_size,
            "routing_mode": routing_mode,
        }
        for key, value in (
            ("sha256", sha256),
            ("site_root_hint", site_root_hint),
            ("entrypoint_hint", entrypoint_hint),
        ):
            if value is not None:
                body[key] = value
        return self._send(
            "POST",
            self._path(app_id, "versions"),
            HostedApplicationVersionStart,
            json_data=body,
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._app_revision(app_id),
        )

    def _check_upload_allowed(
        self, filename: str, artifact_kind: str, byte_size: int
    ) -> None:
        """The local refusal of ``start_version``: type and size against the capabilities."""
        capabilities = self.capabilities()
        if not capabilities.create:
            return
        kind = _artifact_kind_of(filename)
        if artifact_kind != kind:
            raise UnsupportedArtifactError(
                f'"{filename}" is a {kind} file but the artifact kind is {artifact_kind}'
            )
        limits = capabilities.limits or {}
        if not limits:
            return
        limit = limits.get(f"{kind}_bytes")
        if isinstance(limit, bool) or not isinstance(limit, (int, float)):
            raise HostedAppError(
                f"The capabilities carry no size limit for {kind} files",
                code="LIMITS_UNAVAILABLE",
            )
        if byte_size > limit:
            raise UploadTooLargeError(
                f"The {kind} artifact is {byte_size} bytes; the limit is {limit} bytes"
            )

    def upload_artifact(
        self,
        app_id: str,
        version_id: str,
        content: bytes | BinaryIO,
        upload_etag: str,
        generation: int,
    ) -> HostedApplicationUploadReceipt:
        """Send the bytes of the artifact of a started version.

        The upload is guarded by its ``upload_etag`` and generation, so it carries no
        idempotency key.

        Args:
            app_id: Application id
            version_id: Version id from ``start_version``
            content: The artifact bytes, or a binary file object that is streamed
            upload_etag: ``upload_etag`` of ``start_version``
            generation: ``generation`` of ``start_version``
        """
        return self._send(
            "PUT",
            self._path(app_id, "versions", version_id, "artifact"),
            HostedApplicationUploadReceipt,
            data=content,
            if_match=upload_etag,
            upload_generation=generation,
        )

    def complete_version(
        self,
        app_id: str,
        version_id: str,
        upload_id: str,
        sha256: str,
        generation: int,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationVersionQueued:
        """Finish an upload and queue the version for validation.

        Args:
            app_id: Application id
            version_id: Version id
            upload_id: ``upload_id`` of ``start_version``
            sha256: Digest from the upload receipt
            generation: Generation of the upload
            if_match: ``version_etag`` of the upload receipt; read from the version when
                left out
            idempotency_key: Key to repeat the request safely
        """
        return self._send(
            "POST",
            self._path(app_id, "versions", version_id, "complete"),
            HostedApplicationVersionQueued,
            json_data={
                "generation": generation,
                "upload_id": upload_id,
                "sha256": sha256,
            },
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._version_revision(app_id, version_id),
        )

    def upload_version(
        self,
        app_id: str,
        source: "str | PathLike[str] | bytes",
        filename: str | None = None,
        routing_mode: str = "static",
        site_root_hint: str | None = None,
        entrypoint_hint: str | None = None,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationUploadResult:
        """Start, transfer and complete a version in one call; it is then queued for validation.

        The start carries ``idempotency_key`` when given (with ``if_match``, which it needs), so
        a retry after a lost start answer replays that start instead of starting a second
        version; otherwise it gets a fresh key. Complete carries a fresh key and the transfer
        none. A file path is read twice as a stream, once for its sha256 and once for the
        transfer, so the file is never held in memory. Local refusals and the server's refusals
        at start are those of ``start_version``.

        An error after start carries ``upload_handle``: the step reached, the version's latest
        etags and generation (re-read when the step fails, best effort) and the sha256, so the
        caller can reset, complete or cancel the version; nothing is canceled automatically.
        Repeating the whole upload with the same key does not continue it: the replayed start
        answers with the start's etags, which the transfer has moved.

        Args:
            app_id: Application id
            source: Path of the file, or its bytes (then ``filename`` is required)
            filename: Name of the artifact, ``.html``, ``.htm`` or ``.zip``; defaults to the
                base name of a path
            routing_mode: static or spa_history
            site_root_hint: Folder of the site inside a ZIP
            entrypoint_hint: Entry page inside a ZIP
            if_match: ``etag`` of the application; read from the application when left out
            idempotency_key: Key of the start, to repeat a start whose answer was lost; needs
                ``if_match``

        Returns:
            The answer of ``complete_version`` with the ``version_id`` of the started version

        Raises:
            InvalidRequestError: Bytes were given without a filename, or the key is malformed
                or comes without ``if_match``; nothing is sent
            HostedAppError: The matching subclass for a refusal; one raised after start
                carries ``upload_handle``
        """
        _require_if_match_with_key(idempotency_key, if_match)
        path: str | None = None
        content = b""
        if isinstance(source, (bytes, bytearray)):
            if not filename:
                raise InvalidRequestError(
                    "filename is required when the source is bytes",
                    code="INVALID_REQUEST",
                )
            content = bytes(source)
        else:
            path = os.fspath(source)
            filename = filename or os.path.basename(path)
        # Checked before the file is read, and sent as the version's artifact kind.
        kind = _artifact_kind_of(filename)
        if path is None:
            byte_size = len(content)
            sha256 = hashlib.sha256(content).hexdigest()
        else:
            byte_size = os.stat(path).st_size
            digest = hashlib.sha256()
            with open(path, "rb") as stream:
                while chunk := stream.read(_HASH_CHUNK):
                    digest.update(chunk)
            sha256 = digest.hexdigest()

        started = self.start_version(
            app_id,
            filename,
            kind,
            byte_size,
            if_match=if_match,
            sha256=sha256,
            routing_mode=routing_mode,
            site_root_hint=site_root_hint,
            entrypoint_hint=entrypoint_hint,
            idempotency_key=idempotency_key,
        )
        handle = HostedApplicationUploadHandle(
            step="transfer",
            version_id=started.version_id,
            upload_id=started.upload_id,
            generation=started.generation,
            version_etag=started.version_etag,
            upload_etag=started.upload_etag,
            sha256=sha256,
        )

        try:
            if path is None:
                receipt = self.upload_artifact(
                    app_id,
                    started.version_id,
                    content,
                    started.upload_etag,
                    started.generation,
                )
            else:
                with open(path, "rb") as body:
                    receipt = self.upload_artifact(
                        app_id,
                        started.version_id,
                        body,
                        started.upload_etag,
                        started.generation,
                    )
            handle.version_etag = receipt.version_etag or handle.version_etag
            handle.upload_etag = receipt.upload_etag or handle.upload_etag
        except Exception as error:
            self._refresh_upload_handle(app_id, handle)
            raise _with_upload_handle(error, handle)

        handle.step = "complete"
        try:
            queued = self.complete_version(
                app_id,
                started.version_id,
                started.upload_id,
                sha256,
                started.generation,
                if_match=handle.version_etag,
            )
        except Exception as error:
            self._refresh_upload_handle(app_id, handle)
            raise _with_upload_handle(error, handle)
        return HostedApplicationUploadResult(
            **queued.model_dump(), version_id=started.version_id
        )

    def wait_for_validation(
        self,
        app_id: str,
        version_id: str,
        timeout: float = 1200.0,
        interval: float = 5.0,
    ) -> HostedApplicationValidationOutcome:
        """Poll a version until validation settles; ``timeout`` and ``interval`` are seconds.

        Polling continues while the version is queued or validating, or failed with a retryable
        code and fewer than 3 retries. The validation report is read for
        ``awaiting_configuration``, ``failed`` and ``rejected``. Each read waits for the server
        at most 30 seconds and never past the deadline. Until the deadline, a read that fails in
        passing is repeated after ``interval``: a busy service (429/503, after the larger of
        ``interval`` and its ``Retry-After``), a gateway error (502/504), or no answer at all (a
        dropped connection or a timeout). A missing version and every other error propagate.

        Raises:
            ValidationTimeoutError: Validation did not settle within ``timeout``; its cause is
                the last read that failed in passing, if any
        """
        deadline = time.monotonic() + timeout
        last_failure: BaseException | None = None

        def pause(seconds: float) -> None:
            time.sleep(max(0.0, min(seconds, deadline - time.monotonic())))

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValidationTimeoutError(
                    f"Validation of version {version_id} did not settle in {timeout}s"
                ) from last_failure
            cap = min(remaining, _POLL_REQUEST_CAP)
            try:
                version = self._read_version(app_id, version_id, timeout=cap)
                if _still_validating(version):
                    pause(interval)
                    continue
                if version.validation_state in (
                    "awaiting_configuration",
                    "failed",
                    "rejected",
                ):
                    report = self._send(
                        "GET",
                        self._path(app_id, "versions", version_id, "validation"),
                        HostedApplicationValidationReport,
                        params={"offset": 0, "limit": 100},
                        timeout=cap,
                    )
                    return HostedApplicationValidationOutcome(
                        version=version, report=report
                    )
                return HostedApplicationValidationOutcome(version=version)
            except Exception as error:
                if not _is_passing_read_failure(error):
                    raise
                last_failure = error
                wait = interval
                if isinstance(error, ServiceBusyError):
                    wait = max(interval, error.retry_after or 0)
                pause(wait)

    def _refresh_upload_handle(
        self, app_id: str, handle: HostedApplicationUploadHandle
    ) -> None:
        """Best effort: put the version's current etags and generation into ``handle``.

        The platform moves them when it accepts a transfer, before the bytes arrive, so the
        ones from the start no longer match after a failed transfer. A failed read leaves the
        handle as it was.
        """
        try:
            version = self._read_version(
                app_id, handle.version_id, timeout=_POLL_REQUEST_CAP
            )
        except Exception:  # the caller can read the version itself
            return
        upload = version.upload or {}
        if version.etag:
            handle.version_etag = version.etag
        if upload.get("etag"):
            handle.upload_etag = upload["etag"]
        if upload.get("generation") is not None:
            handle.generation = upload["generation"]

    def get_version(self, app_id: str, version_id: str) -> HostedApplicationVersion:
        """Get one version with its validation state."""
        return self._read_version(app_id, version_id)

    def download_original(
        self,
        app_id: str,
        version_id: str | None = None,
        timeout: tuple[float, float] = (10.0, 60.0),
    ) -> HostedApplicationDownload:
        """Stream the original artifact of the live version, or of one version.

        A manager of the application can download any version; a person given download access
        (see ``allow_download``) only the live one. The body is not read here: read it with
        ``iter_content`` and close the result, or use it as a context manager.

        Args:
            app_id: Application id
            version_id: Version to download; the live version when ``None``
            timeout: ``(connect, read)`` seconds; the read timeout applies to each wait for
                data, so a stalled download fails instead of hanging

        Returns:
            The stream with ``filename``, ``content_type`` and ``content_length``

        Raises:
            NotManagerError: The caller does not manage the application and, on the live route,
                has no download access either
            NoLiveVersionError: No version is live (live route only)
            VersionNotDownloadableError: The version has no artifact to download
            HostedAppNotFoundError: Nothing else explains the 404
            ServiceBusyError: Downloads are busy; see ``retry_after``
        """
        path = (
            self._path(app_id, "original")
            if version_id is None
            else self._path(app_id, "versions", version_id, "original")
        )
        try:
            response = self._send(
                "GET", path, requests.Response, stream=True, timeout=timeout
            )
        except HostedAppNotFoundError as error:
            raise self._classify_download_not_found(
                app_id, version_id, error
            ) from error
        headers = response.headers
        length = (headers.get("Content-Length") or "").strip()
        return HostedApplicationDownload(
            response,
            filename=_parse_content_disposition(headers.get("Content-Disposition")),
            content_type=headers.get("Content-Type") or "",
            content_length=int(length) if re.fullmatch(r"[0-9]+", length) else None,
        )

    def _classify_download_not_found(
        self, app_id: str, version_id: str | None, original: HostedAppNotFoundError
    ) -> HostedAppNotFoundError:
        """Name why a download got a 404, with at most one application and one version read.

        A failed lookup keeps a plain not-found error with the download's 404 as its cause.
        """

        def refuse(
            error_class: type[HostedAppNotFoundError], message: str
        ) -> HostedAppNotFoundError:
            return error_class(
                message,
                code=original.code,
                status_code=404,
                details=original.details,
                body=original.body,
                response=original.response,
                retry_after=original.retry_after,
            )

        try:
            app = self.get_application(app_id)
            manager = _can_write(app)
            # The server sends ``can_download_live`` to managers and to people with download access,
            # which covers the live version only.
            if not manager and (
                version_id is not None or app.can_download_live is None
            ):
                return refuse(
                    NotManagerError,
                    "Only a manager of the application can download its original"
                    if version_id is not None
                    else "Only a manager of the application or a person with download access "
                    "can download its original",
                )
            if version_id is None and app.has_active_version is False:
                return refuse(NoLiveVersionError, "The application has no live version")
            if not manager:
                # Versions are shown to managers only, so the application's own flag decides.
                if app.can_download_live is False:
                    return refuse(
                        VersionNotDownloadableError, "The version cannot be downloaded"
                    )
                return refuse(HostedAppNotFoundError, str(original))
            target = version_id or app.active_version_id
            if target:
                version = self.get_version(app_id, target)
                if (
                    version.validation_state in ("failed", "canceled", "rejected")
                    or version.security_state == "blocked"
                    or version.can_download is False
                ):
                    return refuse(
                        VersionNotDownloadableError, "The version cannot be downloaded"
                    )
        except Exception:  # a failed lookup leaves the download's own 404
            pass
        return refuse(HostedAppNotFoundError, str(original))

    def _read_version(
        self, app_id: str, version_id: str, timeout: float | None = None
    ) -> HostedApplicationVersion:
        return self._send(
            "GET",
            self._path(app_id, "versions", version_id),
            HostedApplicationVersion,
            timeout=timeout,
        )

    def list_versions(
        self, app_id: str, limit: int = 20, cursor: str | None = None
    ) -> HostedApplicationVersionList:
        """List the versions of an application, newest first."""
        params: dict[str, Any] = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        return self._send(
            "GET",
            self._path(app_id, "versions"),
            HostedApplicationVersionList,
            params=params,
        )

    def get_version_validation(
        self, app_id: str, version_id: str, offset: int = 0, limit: int = 100
    ) -> HostedApplicationValidationReport:
        """Get the validation report of a version."""
        return self._send(
            "GET",
            self._path(app_id, "versions", version_id, "validation"),
            HostedApplicationValidationReport,
            params={"offset": offset, "limit": limit},
        )

    def configure_version(
        self,
        app_id: str,
        version_id: str,
        site_root: str,
        entrypoint_path: str,
        routing_mode: str,
        candidate_manifest_digest: str,
        configuration_revision: int,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationVersionQueued:
        """Choose the site root and entry page of a version that awaits configuration.

        Take ``site_root`` and ``entrypoint_path`` from the ``roots`` and ``entries`` of
        the validation report, and the digest and revision from the same report. Without
        ``if_match`` the ``etag`` of the version is read first.
        """
        return self._send(
            "PUT",
            self._path(app_id, "versions", version_id, "configuration"),
            HostedApplicationVersionQueued,
            json_data={
                "site_root": site_root,
                "entrypoint_path": entrypoint_path,
                "routing_mode": routing_mode,
                "candidate_manifest_digest": candidate_manifest_digest,
                "configuration_revision": configuration_revision,
            },
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._version_revision(app_id, version_id),
        )

    def cancel_version(
        self,
        app_id: str,
        version_id: str,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationVersionQueued:
        """Cancel a version that is uploading, queued or awaiting configuration.

        Without ``if_match`` the ``etag`` of the version is read first. A version that can no
        longer change raises ``VersionStateError``. Nothing is cancelled automatically.
        """
        return self._send(
            "POST",
            self._path(app_id, "versions", version_id, "cancel"),
            HostedApplicationVersionQueued,
            json_data={},
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._version_revision(app_id, version_id),
        )

    def retry_version(
        self,
        app_id: str,
        version_id: str,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationVersionQueued:
        """Queue validation of a failed version again.

        Without ``if_match`` the ``etag`` of the version is read first. Nothing is retried
        automatically.
        """
        return self._send(
            "POST",
            self._path(app_id, "versions", version_id, "retry"),
            HostedApplicationVersionQueued,
            json_data={},
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._version_revision(app_id, version_id),
        )

    def reset_upload(
        self,
        app_id: str,
        version_id: str,
        generation: int | None = None,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplicationVersionStart:
        """Restart the upload of a version: a new generation with fresh upload etags.

        Without ``generation`` or ``if_match`` the version is read once and its upload
        ``generation`` and ``etag`` are used; ``idempotency_key`` needs ``if_match``, as for
        every change that reads the revision. A version without an upload raises
        ``HostedAppError`` and nothing is sent. Nothing is reset automatically.

        Args:
            app_id: Application id
            version_id: Version id
            generation: Generation of the upload to reset
            if_match: ``etag`` of the upload (not of the version)
            idempotency_key: Key to repeat the request safely
        """
        key = _resolve_idempotency_key(idempotency_key)
        _require_if_match_with_key(idempotency_key, if_match)
        if generation is None or if_match is None:
            upload = self.get_version(app_id, version_id).upload or {}
            upload_etag = upload.get("etag")
            upload_generation = upload.get("generation")
            if not upload_etag or upload_generation is None:
                raise HostedAppError(
                    "The version has no upload to reset",
                    idempotency_key=key,
                    if_match=if_match,
                )
            if generation is None:
                generation = upload_generation
            if if_match is None:
                if_match = upload_etag
        return self._send(
            "POST",
            self._path(app_id, "versions", version_id, "reset-upload"),
            HostedApplicationVersionStart,
            json_data={"generation": generation},
            if_match=if_match,
            idempotency_key=key,
        )

    def select_version(
        self,
        app_id: str,
        version_id: str,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplication:
        """Make an accepted version the working version; the live version is untouched.

        Without ``if_match`` the ``etag`` of the application is read first.
        """
        return self._send(
            "POST",
            self._path(app_id, "select-version"),
            HostedApplication,
            json_data={"version_id": version_id},
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._app_revision(app_id),
        )

    def activate(
        self,
        app_id: str,
        version_id: str,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplication:
        """Make an accepted version the live version that recipients open.

        Without ``if_match`` the ``etag`` of the application is read first.
        """
        return self._send(
            "POST",
            self._path(app_id, "activate"),
            HostedApplication,
            json_data={"version_id": version_id},
            if_match=if_match,
            idempotency_key=idempotency_key,
            revision=self._app_revision(app_id),
        )

    def marketplace_publish(
        self,
        app_id: str,
        if_match: str,
        idempotency_key: str | None = None,
        categories: list[str] | None = None,
    ) -> HostedApplication:
        """Publish an application to the marketplace.

        Args:
            app_id: Application id
            if_match: ``etag`` of the application
            idempotency_key: Key to repeat the request safely
            categories: 1 to 3 category ids to publish under; they replace the
                categories of the application. The platform refuses a publication
                without them, so leaving this out only works against a platform
                that does not ask for categories.
        """
        return self._send(
            "POST",
            self._path(app_id, "marketplace", "publish"),
            HostedApplication,
            json_data={} if categories is None else {"categories": categories},
            if_match=if_match,
            idempotency_key=idempotency_key,
        )

    def marketplace_unpublish(
        self, app_id: str, if_match: str, idempotency_key: str | None = None
    ) -> HostedApplication:
        """Remove an application from the marketplace."""
        return self._send(
            "POST",
            self._path(app_id, "marketplace", "unpublish"),
            HostedApplication,
            json_data={},
            if_match=if_match,
            idempotency_key=idempotency_key,
        )

    def share_with_users(
        self, app_id: str, user_ids: list[str]
    ) -> HostedApplicationSharedWith:
        """Grant view access by name (owner only)."""
        return self._send(
            "POST",
            self._path(app_id, "share"),
            HostedApplicationSharedWith,
            json_data={"user_ids": user_ids},
        )

    def unshare(self, app_id: str, user_ids: list[str]) -> HostedApplicationSharedWith:
        """Revoke the view access granted by name (owner only)."""
        return self._send(
            "DELETE",
            self._path(app_id, "share"),
            HostedApplicationSharedWith,
            json_data={"user_ids": user_ids},
        )

    def shared_with(self, app_id: str) -> HostedApplicationSharedWith:
        """People the application is shared with by name (owner only)."""
        return self._send(
            "GET", self._path(app_id, "shared-with"), HostedApplicationSharedWith
        )

    def allow_download(
        self, app_id: str, user_ids: list[str]
    ) -> HostedApplicationSharedWith:
        """Let people download the live original (sharing managers only).

        Someone without view access gets it first. The answer lists everyone the application
        is shared with; ``can_download`` of each entry says who may download.
        """
        return self._send(
            "POST",
            self._path(app_id, "download-access"),
            HostedApplicationSharedWith,
            json_data={"user_ids": user_ids},
        )

    def stop_download(
        self, app_id: str, user_ids: list[str]
    ) -> HostedApplicationSharedWith:
        """Stop people downloading the live original (sharing managers only).

        They keep their view access; ``unshare`` takes both away.
        """
        return self._send(
            "DELETE",
            self._path(app_id, "download-access"),
            HostedApplicationSharedWith,
            json_data={"user_ids": user_ids},
        )

    def sharable_users(self, app_id: str, q: str) -> HostedApplicationSharableUsers:
        """Directory users matching ``q`` that can be granted access (owner only)."""
        return self._send(
            "GET",
            self._path(app_id, "sharable-users"),
            HostedApplicationSharableUsers,
            params={"q": q},
        )

    def get_share_link(self, app_id: str) -> HostedApplicationShareLink:
        """The live share link of an application, if any (owner only)."""
        return self._send(
            "GET", self._path(app_id, "share-link"), HostedApplicationShareLink
        )

    def create_share_link(self, app_id: str) -> HostedApplicationShareLink:
        """Create the share link of an application, or get the live one (owner only)."""
        return self._send(
            "POST", self._path(app_id, "share-link"), HostedApplicationShareLink
        )

    def delete_share_link(self, app_id: str) -> HostedApplicationShareLink:
        """Revoke the share link and the access it gave."""
        return self._send(
            "DELETE", self._path(app_id, "share-link"), HostedApplicationShareLink
        )

    def open_share_link(self, token: str) -> HostedApplicationShareLinkTarget:
        """Open a share link: the caller gets view access and the application id."""
        # The transport never logs a request body, so the token stays out of the debug log.
        return self._send(
            "POST",
            f"{_BASE}/share-links/open",
            HostedApplicationShareLinkTarget,
            json_data={"token": token},
        )

    def launch(
        self,
        app_id: str,
        purpose: str = "published_view",
        version_id: str | None = None,
        path: str | None = None,
    ) -> HostedApplicationLaunch:
        """Get a one-use launch ticket for opening an application.

        Args:
            app_id: Application id
            purpose: published_view (the live version, for readers) or owner_preview
                (the working version, for managers)
            version_id: Version to open, for an owner preview
            path: Page of the version to open; the entry page when omitted
        """
        body: dict[str, Any] = {"purpose": purpose}
        if version_id is not None:
            body["version_id"] = version_id
        if path is not None:
            body["path"] = path
        return self._send(
            "POST",
            self._path(app_id, "launch"),
            HostedApplicationLaunch,
            json_data=body,
        )

    def suspend_application(
        self,
        app_id: str,
        reason: str,
        if_match: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplication:
        """Take an application down at once (platform administrators only)."""
        return self._security(
            app_id, "suspend", {"reason": reason}, if_match, idempotency_key
        )

    def reinstate_application(
        self,
        app_id: str,
        reason: str,
        if_match: str,
        version_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> HostedApplication:
        """Bring a suspended application back (an administrator other than its creator)."""
        body: dict[str, Any] = {"reason": reason}
        if version_id is not None:
            body["version_id"] = version_id
        return self._security(app_id, "reinstate", body, if_match, idempotency_key)

    def _security(
        self,
        app_id: str,
        action: str,
        body: dict[str, Any],
        if_match: str | None,
        idempotency_key: str | None,
    ) -> HostedApplication:
        return self._send(
            "POST",
            f"{_ADMIN_BASE}/{quote(str(app_id), safe='')}/security/{action}",
            HostedApplication,
            json_data=body,
            if_match=if_match,
            idempotency_key=idempotency_key,
        )
