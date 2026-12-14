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

"""Project budget models for the CodeMie SDK.

Typed from the platform's project budget group models. Unknown fields are ignored.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProjectBudgetCategoryName = Literal["platform", "cli", "premium_models"]

ProjectBudgetErrorKind = Literal[
    "invalid_request",
    "project_not_found",
    "no_budget",
    "already_has_budget",
    "multiple_active_groups",
    "not_found_at_read_time",
    "outcome_unknown",
    "unavailable",
    "access_denied",
]


class ProjectBudgetError(Exception):
    """Error raised by the project budget operations; ``kind`` is the discriminator.

    Attributes:
        kind: One of the ``ProjectBudgetErrorKind`` values.
        project: Project name the error is about, when known.
        cause: The underlying error, when there is one.
        causes: Several underlying errors (for example an unknown outcome carries both).
        status: HTTP status of the platform answer, when there was one.
        reason: The platform's reason text (message, then details), when there was one.
        has_ungrouped_budgets: For ``no_budget`` and ``already_has_budget``: True when the
            project has budgets outside any group, False when it has none, None when the
            check could not decide (enforcement off, project not listed, read failed).
    """

    def __init__(
        self,
        kind: ProjectBudgetErrorKind,
        message: str | None = None,
        *,
        project: str | None = None,
        cause: BaseException | None = None,
        causes: list[BaseException] | None = None,
        status: int | None = None,
        reason: str | None = None,
        has_ungrouped_budgets: bool | None = None,
    ):
        super().__init__(message if message is not None else kind)
        self.kind = kind
        self.project = project
        self.cause = cause
        self.causes = list(causes) if causes else []
        self.status = status
        self.reason = reason
        self.has_ungrouped_budgets = has_ungrouped_budgets
        if cause is not None:
            self.__cause__ = cause


class ProjectBudgetCategory(BaseModel):
    """One category budget of a project budget group."""

    model_config = ConfigDict(extra="ignore")

    budget_id: str
    category: str
    max_budget: float
    soft_budget: float
    budget_duration: str
    member_count: int
    allocated_member_budget_total: float
    zero_limit_member_count: int = 0
    provider_sync_status: str | None = None
    budget_reset_at: str | None = None
    created_at: datetime | None = None


class ProjectBudgetGroup(BaseModel):
    """A project budget group. Removed groups carry ``deleted_at``."""

    model_config = ConfigDict(extra="ignore")

    group_id: str
    project_name: str
    name: str = ""
    budget_duration: str
    total_amount: float
    description: str | None = None
    created_by: str
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None
    categories: list[ProjectBudgetCategory] = Field(default_factory=list)
    notification_owner_email: str | None = None
    soft_limit_notify_once: bool = False
    soft_limit_notification_enabled: bool = False


class ProjectBudgetGroupList(BaseModel):
    """List response of the group endpoint: not paged, includes removed groups."""

    model_config = ConfigDict(extra="ignore")

    items: list[ProjectBudgetGroup] = Field(default_factory=list)
    total: int = 0


class ProjectBudgetMember(BaseModel):
    """A member allocation of a category budget. ``sync_status`` is ``FAILED`` when a sync failed."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    allocation_mode: str
    allocated_soft_budget: float
    allocated_max_budget: float
    sync_status: str | None = None
    budget_id: str | None = None


class ProjectBudgetMembersResponse(BaseModel):
    """Members response of one category budget."""

    model_config = ConfigDict(extra="ignore")

    data: list[ProjectBudgetMember] = Field(default_factory=list)


class ProjectBudgetAssignResult(BaseModel):
    """Outcome of assigning a budget to a project.

    ``outcome`` is ``created``, ``created_response_lost`` (the create response was lost but the
    group is there) or ``different_budget_exists`` (another active group is there).
    """

    model_config = ConfigDict(extra="ignore")

    group: ProjectBudgetGroup
    outcome: Literal["created", "created_response_lost", "different_budget_exists"]


class ProjectBudgetActionResult(BaseModel):
    """Outcome of an action (reset, rebalance) followed by a member read.

    ``members_error`` is set when the action was applied but a member read failed. It holds the
    original exception object (platform reason and response preserved), not a message.
    """

    model_config = ConfigDict(extra="ignore", arbitrary_types_allowed=True)

    group: ProjectBudgetGroup
    members: list[ProjectBudgetMember] = Field(default_factory=list)
    failed_members: list[ProjectBudgetMember] = Field(default_factory=list)
    members_error: Exception | None = None
