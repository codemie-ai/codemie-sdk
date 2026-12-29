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

"""Hosted application models for the CodeMie SDK.

Shapes of the management API under ``/v1/hosted-applications``: applications, their
versions and uploads, sharing and the launch ticket of a viewing session.
"""

from types import TracebackType
from typing import Any, Iterator, Literal

import requests
from pydantic import BaseModel, ConfigDict, Field


class HostedApplicationCapabilities(BaseModel):
    """What the caller may do with hosted applications on this stand."""

    model_config = ConfigDict(extra="ignore")

    create: bool = Field(description="The caller may create applications")
    view: bool = Field(description="The caller may open applications")
    disabled_reason: str | None = Field(
        default=None, description="Why the feature is unavailable, when it is"
    )
    launch_policy: dict[str, Any] | None = None
    limits: dict[str, Any] = Field(default_factory=dict)


class HostedApplicationUsage(BaseModel):
    """Storage quota of the caller, in bytes."""

    model_config = ConfigDict(extra="ignore")

    byte_limit: int
    available_bytes: int
    stored_bytes: int
    reserved_bytes: int


class HostedApplicationCreator(BaseModel):
    """The user who created an application."""

    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    username: str | None = None
    name: str | None = None


class HostedApplicationCategory(BaseModel):
    """A category of an application: its id and its name."""

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str


class HostedApplication(BaseModel):
    """An application as the caller sees it.

    The fields after ``has_cover`` are present for managers only.
    """

    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    description: str | None = None
    artifact_kind: str | None = None
    updated_at: str | None = None
    publisher: dict[str, Any] | None = None
    project: str | None = None
    shared: bool = False
    is_global: bool = False
    categories: list[HostedApplicationCategory] = Field(
        default_factory=list,
        description="Categories of the application, in the order they were set",
    )
    created_by: HostedApplicationCreator | None = None
    user_abilities: list[str] = Field(default_factory=list)
    can_share: bool = False
    can_moderate: bool = False
    suspended: bool = False
    suspension_refuses: Any = None
    has_active_version: bool = False
    can_download_live: bool | None = Field(
        default=None,
        description=(
            "Whether the caller can download the live original now; null when the server "
            "does not say, such as for a person without download access"
        ),
    )
    has_cover: bool = False
    unique_users_count: int | None = Field(
        default=None,
        description="Distinct users who opened the application; null until it is published",
    )
    selected_version_id: str | None = None
    active_version_id: str | None = None
    lifecycle_state: str | None = None
    revision: int | None = None
    etag: str | None = Field(
        default=None, description="Value to send as If-Match on the next change"
    )
    created_at: str | None = None


class HostedApplicationList(BaseModel):
    """One page of applications."""

    model_config = ConfigDict(extra="ignore")

    items: list[HostedApplication] = Field(default_factory=list)
    next_cursor: str | None = None


class HostedApplicationVersionStart(BaseModel):
    """A new version whose artifact is yet to be uploaded."""

    model_config = ConfigDict(extra="ignore")

    version_id: str
    sequence: int
    upload_id: str
    generation: int
    expires_at: str | None = None
    upload_path: str | None = None
    upload_etag: str
    version_etag: str
    app_etag: str
    limits: dict[str, Any] = Field(default_factory=dict)


class HostedApplicationUploadReceipt(BaseModel):
    """Receipt of a stored artifact."""

    model_config = ConfigDict(extra="ignore")

    upload_id: str
    generation: int
    state: str
    received_bytes: int
    sha256: str
    upload_etag: str
    version_etag: str


class HostedApplicationVersionQueued(BaseModel):
    """Answer to completing an upload, configuring or retrying a version: validation is queued."""

    model_config = ConfigDict(extra="ignore")

    job_id: str | None = None
    state: str
    version_etag: str | None = None
    upload_etag: str | None = None


class HostedApplicationUploadResult(HostedApplicationVersionQueued):
    """Answer of ``upload_version``: complete's answer with the started version's id."""

    version_id: str


class HostedApplicationWorkspaceSend(BaseModel):
    """Answer of ``send_workspace_artifact``: the application and the version the send stored."""

    model_config = ConfigDict(extra="ignore")

    app_id: str
    name: str
    version_id: str
    validation_state: str
    excluded: list[str] = Field(
        default_factory=list,
        description="Workspace paths the packer left out of the ZIP",
    )
    content_changed: bool = Field(
        default=False,
        description="A retry of the same send key found other workspace bytes; the earlier version was kept",
    )


class HostedApplicationVersion(BaseModel):
    """A version of an application with its validation state."""

    model_config = ConfigDict(extra="ignore")

    id: str
    sequence: int
    filename: str | None = None
    artifact_kind: str | None = None
    expected_bytes: int | None = None
    validation_state: str = Field(
        description=(
            "uploading, queued, validating, awaiting_configuration, accepted, "
            "failed, rejected or canceled"
        )
    )
    security_state: str | None = None
    can_preview: bool = False
    can_activate: bool = False
    can_download: bool | None = None
    revision: int | None = None
    etag: str | None = None
    configuration_revision: int | None = None
    requested_configuration: dict[str, Any] = Field(default_factory=dict)
    candidate_manifest_digest: str | None = None
    upload: dict[str, Any] | None = None
    created_at: str | None = None
    job: dict[str, Any] | None = None
    accepted: dict[str, Any] | None = None


class HostedApplicationVersionList(BaseModel):
    """One page of versions, newest first."""

    model_config = ConfigDict(extra="ignore")

    items: list[HostedApplicationVersion] = Field(default_factory=list)
    next_cursor: str | None = None


class HostedApplicationUploadHandle(BaseModel):
    """Where a partial ``upload_version`` stopped, with the latest etags.

    Set as ``upload_handle`` on an error raised after the version was started; use it to
    complete, reset or cancel the version. ``step`` is the step that failed; an error at
    start carries no handle, as no version exists yet. The etags and generation are re-read
    from the version when the step fails (best effort), as the platform moves them when it
    accepts the transfer, before the bytes arrive. ``sha256`` is the digest of the artifact,
    which ``complete_version`` needs.
    """

    model_config = ConfigDict(extra="ignore")

    step: Literal["transfer", "complete"]
    version_id: str
    upload_id: str
    generation: int
    version_etag: str | None = None
    upload_etag: str | None = None
    sha256: str | None = None


class HostedApplicationValidationReport(BaseModel):
    """Validation report of a version: detected options, findings and the rejection code."""

    model_config = ConfigDict(extra="ignore")

    state: str
    job_id: str | None = None
    phase: str | None = None
    candidate_manifest_digest: str | None = None
    roots: list[str] = Field(default_factory=list)
    entries: list[str] = Field(default_factory=list)
    warnings: list[Any] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    configuration_revision: int | None = None
    file_count: int = 0
    expanded_bytes: int = 0
    next_offset: int | None = None
    error_code: str | None = None
    scanner: Any = None
    policy_version: str | None = None
    etag: str | None = None


class HostedApplicationLaunch(BaseModel):
    """Launch ticket: the form a browser posts to the content origin to open a version."""

    model_config = ConfigDict(extra="ignore")

    method: str
    version_id: str
    policy_version: str | None = None
    content_origin: str
    action: str
    ticket: str = Field(repr=False)
    issued_at: str | None = None
    expires_at: str | None = None


class HostedApplicationSharedWith(BaseModel):
    """People an application is shared with by name."""

    model_config = ConfigDict(extra="ignore")

    shared_with: list[dict[str, Any]] = Field(default_factory=list)


class HostedApplicationSharableUsers(BaseModel):
    """Directory users that can be granted access."""

    model_config = ConfigDict(extra="ignore")

    users: list[dict[str, Any]] = Field(default_factory=list)


class HostedApplicationShareLinkInfo(BaseModel):
    """A share link of an application."""

    model_config = ConfigDict(extra="ignore")

    id: str
    token: str = Field(repr=False)
    created_at: str | None = None


class HostedApplicationShareLink(BaseModel):
    """The live share link of an application, or none."""

    model_config = ConfigDict(extra="ignore")

    link: HostedApplicationShareLinkInfo | None = None


class HostedApplicationShareLinkTarget(BaseModel):
    """Answer to opening a share link: the application it leads to."""

    model_config = ConfigDict(extra="ignore")

    app_id: str


class HostedApplicationDeletion(BaseModel):
    """Answer to deleting an application: the purge is queued."""

    model_config = ConfigDict(extra="ignore")

    state: str
    job_id: str | None = None
    application: dict[str, Any] | None = None


class HostedApplicationDeletionStatus(BaseModel):
    """Progress of the purge of a deleted application."""

    model_config = ConfigDict(extra="ignore")

    state: str = Field(description="purging or purged")
    app_id: str
    remaining_prefixes: int = 0
    charged_bytes: int = 0
    etag: str | None = None


class HostedApplicationValidationOutcome(BaseModel):
    """The settled version from ``wait_for_validation``, with its report when it has one.

    The report is attached for ``awaiting_configuration``, ``failed`` and ``rejected``.
    """

    model_config = ConfigDict(extra="ignore")

    version: HostedApplicationVersion
    report: HostedApplicationValidationReport | None = None


class HostedApplicationDownload:
    """The original artifact of a version, streamed from the server.

    The body is never held whole: read it in chunks with ``iter_content``, then the connection
    is closed. Use the object as a context manager, or call ``close``, to stop early.

    Attributes:
        filename: Base name from ``Content-Disposition``, or ``None`` when there is no usable name
        content_type: The ``Content-Type`` header, or an empty string when absent
        content_length: Size in bytes from ``Content-Length``, or ``None`` when absent or unusable
    """

    def __init__(
        self,
        response: requests.Response,
        filename: str | None,
        content_type: str,
        content_length: int | None,
    ):
        """Wrap a streamed response; ``HostedApplicationService.download_original`` builds this."""
        self._response = response
        self.filename = filename
        self.content_type = content_type
        self.content_length = content_length

    def iter_content(self, chunk_size: int = 65536) -> Iterator[bytes]:
        """Yield the body in chunks; the connection closes when the iteration ends or fails."""
        try:
            yield from self._response.iter_content(chunk_size=chunk_size)
        finally:
            self.close()

    def close(self) -> None:
        """Close the connection; safe to call more than once."""
        self._response.close()

    def __enter__(self) -> "HostedApplicationDownload":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
