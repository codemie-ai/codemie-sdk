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

"""Scheduler service for the CodeMie SDK."""

from ..models.scheduler import SchedulerFilterOptions
from ..models.scheduler import SchedulerListResponse
from ..models.scheduler import SchedulerListItem
from ..models.scheduler import SchedulerRunDetail
from ..models.scheduler import SchedulerRunListResponse
from ..models.scheduler import SchedulerRunNowResponse
from ..utils import ApiRequestHandler, TokenSource


class SchedulerService:
    """Service for reading CodeMie schedulers."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the scheduler service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def list(
        self,
        page: int = 0,
        per_page: int = 10,
        owner_type: str | None = None,
    ) -> SchedulerListResponse:
        """List the schedulers visible to the caller.

        Calls ``GET /v1/schedulers``. The page size is sent as ``pageSize`` and the
        owner filter as ``ownerType``, the names the API defines.

        Args:
            page: Page number (0-indexed)
            per_page: Items per page (1 to 100)
            owner_type: Optional scope view, ``"all"``, ``"user"`` or ``"project"``.
                ``None`` omits the parameter, which is the API's default listing.

        Returns:
            SchedulerListResponse with the scheduler rows and pagination info

        Raises:
            HTTPError: If the request fails
        """
        params: dict[str, str | int] = {"page": page, "pageSize": per_page}
        if owner_type is not None:
            params["ownerType"] = owner_type

        return self._api.get(
            "/v1/schedulers",
            SchedulerListResponse,
            params=params,
            wrap_response=False,
        )

    def filter_options(self, owner_type: str | None = None) -> SchedulerFilterOptions:
        """Get the resources and projects the scheduler list can be filtered by.

        Calls ``GET /v1/schedulers/filter-options``. The scope is sent as
        ``ownerType``, the name the API defines.

        Args:
            owner_type: Optional scope view, ``"all"``, ``"user"`` or ``"project"``.
                ``None`` omits the parameter, which is the API's default options.

        Returns:
            SchedulerFilterOptions with the resources and projects of the schedulers
            visible in that scope

        Raises:
            HTTPError: If the request fails
        """
        params: dict[str, str] = {}
        if owner_type is not None:
            params["ownerType"] = owner_type

        return self._api.get(
            "/v1/schedulers/filter-options",
            SchedulerFilterOptions,
            params=params,
            wrap_response=False,
        )

    def update(self, scheduler_id: str, is_enabled: bool) -> SchedulerListItem:
        """Enable or disable a scheduler.

        Calls ``PATCH /v1/schedulers/{scheduler_id}`` with the body
        ``{"isEnabled": <bool>}``, the field name the API defines.

        Args:
            scheduler_id: ID of the scheduler to change
            is_enabled: The new enabled state

        Returns:
            SchedulerListItem with the scheduler after the change

        Raises:
            HTTPError: If the request fails
        """
        return self._api.patch(
            f"/v1/schedulers/{scheduler_id}",
            SchedulerListItem,
            json_data={"isEnabled": is_enabled},
            wrap_response=False,
        )

    def run(self, scheduler_id: str) -> SchedulerRunNowResponse:
        """Start a manual run of a scheduler now, in addition to its schedule.

        Calls ``POST /v1/schedulers/{scheduler_id}/run``. The API answers 202 with the
        queued run; the trigger engine then executes it like a scheduled run.

        Args:
            scheduler_id: ID of the scheduler to run

        Returns:
            SchedulerRunNowResponse with the run id, status, trigger and start time

        Raises:
            HTTPError: If the request fails, e.g. 404 for a scheduler the caller
                cannot run, or 409 when it is disabled or already running
        """
        return self._api.post(
            f"/v1/schedulers/{scheduler_id}/run",
            SchedulerRunNowResponse,
            wrap_response=False,
        )

    def list_runs(
        self,
        scheduler_id: str | None = None,
        page: int = 0,
        per_page: int = 10,
    ) -> SchedulerRunListResponse:
        """List scheduler runs, newest first.

        Calls ``GET /v1/scheduler-runs``. The scheduler filter is sent as
        ``schedulerId`` and the page size as ``pageSize``, the names the API defines.

        Args:
            scheduler_id: Optional scheduler to list the runs of. ``None`` omits the
                parameter, which lists the runs of every scheduler.
            page: Page number (0-indexed)
            per_page: Items per page (1 to 100)

        Returns:
            SchedulerRunListResponse with the run rows and pagination info

        Raises:
            HTTPError: If the request fails
        """
        params: dict[str, str | int] = {"page": page, "pageSize": per_page}
        if scheduler_id is not None:
            params["schedulerId"] = scheduler_id

        return self._api.get(
            "/v1/scheduler-runs",
            SchedulerRunListResponse,
            params=params,
            wrap_response=False,
        )

    def get_run(self, run_id: str) -> SchedulerRunDetail:
        """Get one scheduler run with its input, result and logs.

        Calls ``GET /v1/scheduler-runs/{run_id}``.

        Args:
            run_id: ID of the run

        Returns:
            SchedulerRunDetail of the run

        Raises:
            HTTPError: If the request fails
        """
        return self._api.get(
            f"/v1/scheduler-runs/{run_id}",
            SchedulerRunDetail,
            wrap_response=False,
        )
