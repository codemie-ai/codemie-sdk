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

"""Cohort service for the CodeMie SDK (administration of user cohorts and their models)."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ..models.cohort import (
    CohortCreateRequest,
    CohortDetail,
    CohortListResponse,
    CohortMemberListResponse,
    CohortModelsRequest,
    CohortModelsResponse,
    CohortStatusResponse,
    CohortUpdateRequest,
    EnrichmentUserListResponse,
    EnrichmentValuesResponse,
    UserCohortListResponse,
)
from ..utils import ApiRequestHandler, TokenSource

_COHORTS = "/v1/admin/cohorts"


def _cohort_path(cohort_id: str, suffix: str = "") -> str:
    if not cohort_id:
        raise ValueError("cohort_id must be a non-empty string")
    return f"{_COHORTS}/{quote(cohort_id, safe='')}{suffix}"


def _present(**params: Any) -> dict[str, Any]:
    """The query parameters that were given; a list is sent as a repeated parameter."""
    return {name: value for name, value in params.items() if value is not None}


class CohortService:
    """Service for the cohort administration routes under ``/v1/admin``.

    Every route needs a platform admin or a maintainer; anyone else gets HTTP 403. Refused
    requests raise ``requests.HTTPError`` with the status and message on ``exc.response``.
    """

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the cohort service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def create(self, request: CohortCreateRequest) -> CohortStatusResponse:
        """Create a custom cohort; its members are filled in the background.

        The answer has the status ``Creating``. Poll ``get`` until the status is ``Ready``
        or ``Failed``. A name in use raises 409, an invalid selection 400.

        Args:
            request: Cohort name and selection rule

        Returns:
            The id and status of the new cohort
        """
        return self._api.post(
            _COHORTS,
            CohortStatusResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def list(
        self,
        *,
        q: str | None = None,
        type: str | list[str] | None = None,
        country: list[str] | None = None,
        job_title: list[str] | None = None,
        primary_skill: list[str] | None = None,
        job_title_group: list[str] | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> CohortListResponse:
        """List custom and predefined cohorts ordered by name.

        Args:
            q: Part of the cohort name, in any letter case
            type: ``custom``, ``predefined`` or both (default)
            country: Accepted values of the common country of the members
            job_title: Accepted values of the common job title
            primary_skill: Accepted values of the common primary skill
            job_title_group: Accepted values of the common job title group
            page: Zero-based page number
            per_page: Page size, 1 to 100 (server default 20)

        Returns:
            One page of cohorts with the total
        """
        return self._api.get(
            _COHORTS,
            CohortListResponse,
            params=_present(
                q=q,
                type=type,
                country=country,
                job_title=job_title,
                primary_skill=primary_skill,
                job_title_group=job_title_group,
                page=page,
                per_page=per_page,
            ),
            wrap_response=False,
        )

    def get(self, cohort_id: str) -> CohortDetail:
        """Get one custom or predefined cohort; an unknown id raises 404.

        Args:
            cohort_id: The cohort identifier

        Returns:
            The cohort with its status and models
        """
        return self._api.get(_cohort_path(cohort_id), CohortDetail, wrap_response=False)

    def update(
        self, cohort_id: str, request: CohortUpdateRequest
    ) -> CohortStatusResponse:
        """Change the name and members of a ``Ready`` custom cohort; its models stay.

        A predefined cohort raises 400.

        Args:
            cohort_id: The cohort identifier
            request: The changes to the current members and, optionally, a new name

        Returns:
            The cohort status after the change
        """
        return self._api.patch(
            _cohort_path(cohort_id),
            CohortStatusResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def delete(self, cohort_id: str) -> None:
        """Delete a custom cohort with its members and models; a predefined one raises 400.

        Args:
            cohort_id: The cohort identifier
        """
        self._api.delete(_cohort_path(cohort_id), None)

    def list_members(
        self,
        cohort_id: str,
        *,
        q: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> CohortMemberListResponse:
        """List the members of a cohort ordered by e-mail.

        Args:
            cohort_id: The cohort identifier
            q: Part of the e-mail or name of a member
            page: Zero-based page number
            per_page: Page size, 1 to 100 (server default 20)

        Returns:
            One page of members with the total
        """
        return self._api.get(
            _cohort_path(cohort_id, "/members"),
            CohortMemberListResponse,
            params=_present(q=q, page=page, per_page=per_page),
            wrap_response=False,
        )

    def set_models(
        self, cohort_id: str, request: CohortModelsRequest
    ) -> CohortModelsResponse:
        """Replace the models the members of a cohort may use, and their default.

        An empty list, an unknown model or an unusable default raises 400.

        Args:
            cohort_id: The cohort identifier
            request: The allowed models and the default among them

        Returns:
            The models as stored: a model by its deployment name, a router by its own name
        """
        return self._api.put(
            _cohort_path(cohort_id, "/models"),
            CohortModelsResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def clear_models(self, cohort_id: str) -> None:
        """Remove the models and the default of a cohort, which lifts its limit.

        Args:
            cohort_id: The cohort identifier
        """
        self._api.delete(_cohort_path(cohort_id, "/models"), None)

    def list_for_user(self, email: str) -> UserCohortListResponse:
        """List the cohorts that contain a user, each with its models and default.

        Args:
            email: E-mail of the user

        Returns:
            The cohorts of the user
        """
        return self._api.get(
            f"{_COHORTS}/by-user",
            UserCohortListResponse,
            params={"email": email},
            wrap_response=False,
        )

    def list_users(
        self,
        *,
        q: str | None = None,
        cohort_id: str | None = None,
        country: list[str] | None = None,
        job_title: list[str] | None = None,
        primary_skill: list[str] | None = None,
        job_title_group: list[str] | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> EnrichmentUserListResponse:
        """List the users that can be chosen for a cohort.

        Args:
            q: Part of the e-mail or name of a user
            cohort_id: Mark the members of this cohort and list them first
            country: Accepted countries
            job_title: Accepted job titles
            primary_skill: Accepted primary skills
            job_title_group: Accepted job title groups
            page: Zero-based page number
            per_page: Page size, 1 to 100 (server default 20)

        Returns:
            One page of users with the total
        """
        return self._api.get(
            "/v1/admin/enrichment-users",
            EnrichmentUserListResponse,
            params=_present(
                q=q,
                cohort_id=cohort_id,
                country=country,
                job_title=job_title,
                primary_skill=primary_skill,
                job_title_group=job_title_group,
                page=page,
                per_page=per_page,
            ),
            wrap_response=False,
        )

    def list_values(
        self, attribute: str, q: str | None = None
    ) -> EnrichmentValuesResponse:
        """List the values users hold for an attribute; an unsupported one raises 400.

        Args:
            attribute: ``country``, ``job_title``, ``primary_skill`` or ``job_title_group``
            q: Part of the value, in any letter case

        Returns:
            Up to 50 values in alphabetical order
        """
        return self._api.get(
            "/v1/admin/enrichment-values",
            EnrichmentValuesResponse,
            params=_present(attribute=attribute, q=q),
            wrap_response=False,
        )
