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

"""Cost center management models for the CodeMie SDK."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CostCenterResponse(BaseModel):
    """Response model for a cost center."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    name: str
    description: str | None = None
    created_by: str
    created_by_name: str | None = None
    created_at: datetime
    project_count: int = 0


class CostCenterLinkedProject(BaseModel):
    """A project linked to a cost center, as listed in the cost center detail."""

    model_config = ConfigDict(extra="ignore")

    name: str
    display_name: str | None = None
    description: str | None = None
    project_type: str | None = None
    created_by: str | None = None
    created_by_name: str | None = None
    created_at: datetime | None = None
    user_count: int = 0
    admin_count: int = 0
    cost_center_id: UUID | None = None
    cost_center_name: str | None = None


class CostCenterDetailResponse(CostCenterResponse):
    """A cost center with the projects linked to it."""

    projects: list[CostCenterLinkedProject] = []


class UpdateCostCenterRequest(BaseModel):
    """Request model for updating a cost center."""

    model_config = ConfigDict(extra="ignore")

    description: str | None = None


class CreateCostCenterRequest(BaseModel):
    """Request model for creating a cost center."""

    model_config = ConfigDict(extra="ignore")

    name: str
    description: str | None = None


class PaginationInfo(BaseModel):
    """Pagination metadata for list responses."""

    model_config = ConfigDict(extra="ignore")

    total: int
    page: int
    per_page: int


class PaginatedCostCenterListResponse(BaseModel):
    """Paginated cost center list response."""

    model_config = ConfigDict(extra="ignore")

    data: list[CostCenterResponse]
    pagination: PaginationInfo


class CostCenterAssignedBudgetSummary(BaseModel):
    """Per-category budget totals aggregated across a cost center's linked projects."""

    model_config = ConfigDict(extra="ignore")

    budget_category: str
    budget_duration: str | None = None
    soft_budget: float
    max_budget: float
    member_count: int
    allocated_member_budget_total: float
    current_spending: float | None = None
    spend_unavailable: bool = False
    spend_partial: bool = False
    spend_missing_amount: float | None = None
    excluded_count: int = 0
    unsynced_count: int = 0


class CostCenterBudgetSummary(BaseModel):
    """Combined budget rollup for a cost center across its linked projects."""

    model_config = ConfigDict(extra="ignore")

    current_spending: float | None = None
    budget_limit: float | None = None
    total_percent: float | None = None
    spend_unavailable: bool = False
    spend_partial: bool = False
    spend_missing_amount: float | None = None
    budgets: list[CostCenterAssignedBudgetSummary] = []


class LinkedProjectBudgetSummary(BaseModel):
    """Budget summary of one project linked to a cost center.

    Unlike the cost center rollup, each ``budgets`` item keeps the reset period
    (``budget_duration``) of this project's own budget; no period is shared across projects.

    The ``budgets`` items reuse ``CostCenterAssignedBudgetSummary``, but here each item is
    one project's own budget for a category, not a total aggregated across linked projects.
    Its rollup-only counts, ``excluded_count`` and ``unsynced_count``, are always 0 for these
    items.
    """

    model_config = ConfigDict(extra="ignore")

    project_name: str
    budget_state: str
    """Known values: ``"assigned"`` (the project has an active budget) and ``"unassigned"``.

    Kept as a plain ``str`` so a value the server adds later does not fail parsing; callers
    should not assume the two known values are exhaustive.
    """
    current_spending: float | None = None
    budget_limit: float | None = None
    total_percent: float | None = None
    spend_unavailable: bool = False
    spend_partial: bool = False
    spend_missing_amount: float | None = None
    budgets: list[CostCenterAssignedBudgetSummary] = []
