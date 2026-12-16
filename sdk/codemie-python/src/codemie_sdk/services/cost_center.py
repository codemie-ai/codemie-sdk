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

"""Cost center management service for the CodeMie SDK (admin endpoints)."""

from uuid import UUID

from ..models.cost_center import (
    CostCenterBudgetSummary,
    CostCenterDetailResponse,
    CostCenterResponse,
    CreateCostCenterRequest,
    LinkedProjectBudgetSummary,
    PaginatedCostCenterListResponse,
    UpdateCostCenterRequest,
)
from ..utils.http import ApiRequestHandler, TokenSource


class CostCenterService:
    """Service for managing cost centers via the CodeMie admin API."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the CostCenterService.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def create_cost_center(
        self,
        name: str,
        description: str | None = None,
    ) -> CostCenterResponse:
        """Create a new cost center (admin-only).

        Args:
            name: Cost center name
            description: Optional description

        Returns:
            CostCenterResponse with the created cost center details including id

        Raises:
            HTTPError: If cost center creation fails
        """
        payload = CreateCostCenterRequest(name=name, description=description)

        return self._api.post(
            "/v1/admin/cost-centers",
            response_model=CostCenterResponse,
            json_data=payload.model_dump(exclude_none=True),
        )

    def get_cost_center(self, cost_center_id: UUID) -> CostCenterDetailResponse:
        """Get one cost center with the projects linked to it.

        Open to the admin, maintainer and auditor roles. The cost center and each
        linked project carry ``created_by`` next to the resolved ``created_by_name``.

        Args:
            cost_center_id: UUID of the cost center

        Returns:
            CostCenterDetailResponse with the cost center and its linked projects

        Raises:
            HTTPError: If the request fails
        """
        return self._api.get(
            f"/v1/admin/cost-centers/{cost_center_id}",
            response_model=CostCenterDetailResponse,
            wrap_response=False,
        )

    def update_cost_center(
        self,
        cost_center_id: UUID,
        description: str | None = None,
    ) -> CostCenterResponse:
        """Update the description of a cost center (admin-only).

        Args:
            cost_center_id: UUID of the cost center
            description: New description

        Returns:
            CostCenterResponse with the updated cost center

        Raises:
            HTTPError: If the update fails
        """
        payload = UpdateCostCenterRequest(description=description)

        return self._api.patch(
            f"/v1/admin/cost-centers/{cost_center_id}",
            response_model=CostCenterResponse,
            json_data=payload.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def delete_cost_center(self, cost_center_id: UUID) -> None:
        """Soft-delete a cost center (admin-only).

        Sets deleted_at on the cost center; does not remove the row.

        Args:
            cost_center_id: UUID of the cost center to delete

        Raises:
            HTTPError: If deletion fails
        """
        self._api.delete(
            f"/v1/admin/cost-centers/{cost_center_id}",
            response_model=dict,
            wrap_response=False,
        )

    def list_cost_centers(
        self,
        page: int = 0,
        per_page: int = 20,
    ) -> PaginatedCostCenterListResponse:
        """List cost centers with pagination (admin-only).

        Args:
            page: Page number (0-indexed)
            per_page: Items per page

        Returns:
            PaginatedCostCenterListResponse with cost centers and pagination info

        Raises:
            HTTPError: If the request fails
        """
        params = {"page": page, "per_page": per_page}

        return self._api.get(
            "/v1/admin/cost-centers",
            response_model=PaginatedCostCenterListResponse,
            params=params,
            wrap_response=False,
        )

    def get_budget_rollup(self, cost_center_id: UUID) -> CostCenterBudgetSummary:
        """Get the budget rollup across the projects linked to a cost center (admin-only).

        Sums the budgets of every linked project per category and overall.

        Args:
            cost_center_id: UUID of the cost center

        Returns:
            CostCenterBudgetSummary with overall spending, limit and percentage plus
            a per-category breakdown

        Raises:
            HTTPError: If the request fails
        """
        return self._api.get(
            f"/v1/admin/cost-centers/{cost_center_id}/budget-rollup",
            response_model=CostCenterBudgetSummary,
            wrap_response=False,
        )

    def get_project_budgets(
        self, cost_center_id: UUID
    ) -> list[LinkedProjectBudgetSummary]:
        """List the budget summary of each project linked to a cost center.

        The route sits under the admin path but is open to the admin, maintainer and auditor
        roles, unlike ``get_budget_rollup``, which is admin-only. The list is ordered by
        project name and includes linked projects without a budget (``budget_state``
        ``"unassigned"``). Each budget item carries its own project's reset period.

        Args:
            cost_center_id: UUID of the cost center

        Returns:
            One LinkedProjectBudgetSummary per linked project, empty when none is linked

        Raises:
            HTTPError: If the request fails
        """
        # An empty body or 204 makes the HTTP layer return None; normalise to a list.
        return (
            self._api.get(
                f"/v1/admin/cost-centers/{cost_center_id}/project-budgets",
                response_model=list[LinkedProjectBudgetSummary],
                wrap_response=False,
            )
            or []
        )
