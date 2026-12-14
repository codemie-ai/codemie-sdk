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

"""Project budget groups service for the CodeMie SDK."""

import functools
from typing import Any, Callable, TypeVar
from urllib.parse import quote

import requests
from pydantic import ValidationError

from ..models.project import ProjectBudgetItem
from ..models.project_budget import (
    ProjectBudgetActionResult,
    ProjectBudgetAssignResult,
    ProjectBudgetError,
    ProjectBudgetGroup,
    ProjectBudgetGroupList,
    ProjectBudgetMember,
    ProjectBudgetMembersResponse,
)
from ..utils import ApiRequestHandler, TokenSource
from .project import ProjectService
from .project_budget_errors import map_typed_error
from .project_budget_rules import (
    active_group,
    resolve_amounts,
    resolve_split,
    validate_assign,
)

_GROUPS_PATH = "/v1/admin/project-budget-groups"
_BUDGETS_PATH = "/v1/admin/project-budgets"

_Method = TypeVar("_Method", bound=Callable[..., Any])


def _maps_platform_errors(method: _Method) -> _Method:
    """Translate a platform 403 of a typed call into ``unavailable`` or ``access_denied``."""

    @functools.wraps(method)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return method(self, *args, **kwargs)
        except ProjectBudgetError:
            raise
        except requests.exceptions.HTTPError as error:
            mapped = map_typed_error(error)
            if mapped is None:
                raise
            project = args[0] if args else kwargs.get("project_name")
            mapped.project = project if isinstance(project, str) else None
            raise mapped from error

    return wrapper  # type: ignore[return-value]


def _already_has_budget(
    project_name: str, cause: BaseException | None = None
) -> ProjectBudgetError:
    return ProjectBudgetError(
        "already_has_budget",
        f"project already has a budget: {project_name}. Assign refuses a project that already has a budget. "
        "Increase, decrease and set total are not yet available in this SDK.",
        project=project_name,
        cause=cause,
    )


def _no_budget(
    project_name: str, has_ungrouped_budgets: bool | None
) -> ProjectBudgetError:
    message = (
        f"project has budgets outside any budget group: {project_name}"
        if has_ungrouped_budgets
        else f"project has no budget: {project_name}"
    )
    return ProjectBudgetError(
        "no_budget",
        message,
        project=project_name,
        has_ungrouped_budgets=has_ungrouped_budgets,
    )


def _status_of(error: BaseException) -> int | None:
    """Response status of an ``HTTPError``; ``None`` when no response arrived."""
    if isinstance(error, requests.exceptions.HTTPError) and error.response is not None:
        return error.response.status_code
    return None


def _is_conflict(error: BaseException) -> bool:
    """True for an ``HTTPError`` whose response status is 409."""
    return _status_of(error) == 409


def _is_definite_refusal(error: BaseException) -> bool:
    """True for a 4xx answer other than 409: the platform refused the create."""
    status = _status_of(error)
    return status is not None and 400 <= status < 500 and status != 409


class ProjectBudgetGroupsService:
    """Service for managing project budget group distributions."""

    def __init__(
        self,
        api_domain: str,
        token: TokenSource,
        verify_ssl: bool = True,
        project_service: ProjectService | None = None,
    ):
        """Initialize the project budget groups service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
            project_service: Service used for the project existence check of the typed
                methods; built from the same arguments when omitted
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)
        self._projects = project_service or ProjectService(
            api_domain, token, verify_ssl
        )

    @_maps_platform_errors
    def get_budget(self, project_name: str) -> ProjectBudgetGroup:
        """Get the active budget group of a project.

        Raises:
            ProjectBudgetError: ``invalid_request`` (blank name, no HTTP call),
                ``project_not_found``, ``no_budget`` or ``multiple_active_groups``. ``no_budget``
                has ``has_ungrouped_budgets``: True when budgets exist outside a group, False when
                none do, None when the check could not decide. A platform 403 is ``unavailable``
                (budget management off) or ``access_denied`` (any other 403, which does not prove
                a missing role), with ``status`` and ``reason``.
            requests.exceptions.HTTPError: Any other platform failure, unchanged.
        """
        return self._resolve(project_name)

    @_maps_platform_errors
    def get_members(self, project_name: str) -> list[ProjectBudgetMember]:
        """Get the members of every category budget of the active group.

        Categories are read one at a time, in category order, and the rows are returned
        flattened. Rows with ``sync_status`` ``FAILED`` are kept.

        Raises:
            ProjectBudgetError: As ``get_budget``, including a 403 on the member read.
            requests.exceptions.HTTPError: Other platform failures, unchanged.
        """
        return self._read_members(self._resolve(project_name))

    @_maps_platform_errors
    def reset(self, project_name: str) -> ProjectBudgetActionResult:
        """Reset the spend counters of the active budget group, then read its members.

        Order: project existence check, active group check (no budget means no POST), ONE POST
        to ``/{group_id}/reset`` with no body, then the members of every category budget of the
        group the platform answers with. The POST is never retried and its errors propagate.
        An answer that cannot be read is ``ProjectBudgetError`` ``outcome_unknown`` (the action may
        be applied; ``cause`` holds the validation error).

        Returns:
            ``ProjectBudgetActionResult``. Members with ``sync_status`` ``FAILED`` are listed in
            ``failed_members`` and do not raise. When a member read fails after the action
            succeeded, the action is NOT failed: ``group`` is returned, ``members`` and
            ``failed_members`` are empty and ``members_error`` holds the original error.

        Raises:
            ProjectBudgetError: As ``get_budget``. A 403 on the POST is ``unavailable`` or
                ``access_denied``, as in ``get_budget``.
            requests.exceptions.HTTPError: A failed POST with another status, or any other
                platform failure before it, unchanged.
        """
        return self._act(project_name, "reset")

    @_maps_platform_errors
    def rebalance(self, project_name: str) -> ProjectBudgetActionResult:
        """Rebalance the member allocations of the active budget group, then read its members.

        Same order, result and errors as ``reset``, on ``/{group_id}/rebalance``.
        """
        return self._act(project_name, "rebalance")

    def _act(self, project_name: str, action: str) -> ProjectBudgetActionResult:
        """POST a group action (no body, no retry), then read the members of the answered group."""
        group = self._resolve(project_name)
        response = self._api.post(
            f"{_GROUPS_PATH}/{quote(group.group_id, safe='')}/{action}",
            dict,
            wrap_response=False,
        )
        try:
            answered = ProjectBudgetGroup.model_validate(response)
        except ValidationError as error:
            # The POST succeeded, so the action may be applied: report it, never retry.
            raise ProjectBudgetError(
                "outcome_unknown",
                f"{action} was sent but the response could not be read, "
                f"it may have been applied: {project_name}",
                project=project_name,
                cause=error,
            ) from error
        try:
            members = self._read_members(answered)
        except Exception as error:  # noqa: BLE001 - the action is applied; report the read apart
            # The action is already applied on the platform, so a failed member read must not
            # fail it. The first failing read stops the loop and rows already read from earlier
            # categories are discarded: the caller gets the group and the original error.
            return ProjectBudgetActionResult(group=answered, members_error=error)
        return ProjectBudgetActionResult(
            group=answered,
            members=members,
            failed_members=[m for m in members if m.sync_status == "FAILED"],
        )

    def _read_members(self, group: ProjectBudgetGroup) -> list[ProjectBudgetMember]:
        """Members of every category budget of ``group``, one read at a time, flattened."""
        members: list[ProjectBudgetMember] = []
        for category in group.categories:
            response = self._api.get(
                f"{_BUDGETS_PATH}/{quote(category.budget_id, safe='')}/members",
                dict,
                wrap_response=False,
            )
            members.extend(ProjectBudgetMembersResponse.model_validate(response).data)
        return members

    @_maps_platform_errors
    def remove(self, project_name: str) -> None:
        """Remove (soft-delete) the active budget group of a project.

        Afterwards the group stays in the list with ``deleted_at`` set, so a later
        ``get_budget`` reports ``no_budget``.

        Raises:
            ProjectBudgetError: As ``get_budget``, including a 403 on the DELETE.
            requests.exceptions.HTTPError: Other platform failures, unchanged.
        """
        group = self._resolve(project_name)
        self._api.delete(
            f"{_GROUPS_PATH}/{quote(group.group_id, safe='')}",
            dict,
            wrap_response=False,
        )

    @_maps_platform_errors
    def assign(
        self,
        project_name: str,
        total_amount: float | None,
        budget_duration: str,
        categories: dict[str, float] | None = None,
        name: str | None = None,
        description: str | None = None,
        category_amounts: dict[str, float] | None = None,
    ) -> ProjectBudgetAssignResult:
        """Create the budget group of a project from a total, a duration and a split.

        The split is either percentages (``categories``) or amounts (``category_amounts``), never
        both. With amounts the total is their sum: pass ``total_amount`` as None, or the sum (a
        different total is refused). Platform must be named among the amounts. An unnamed
        remainder of percentages goes to ``platform``; no split means 100% ``platform``. Order:
        local validation (zero HTTP calls on failure), project existence check, active group check
        (an existing group is refused), then, only when no group is active, one project-list read
        for budgets outside a group (refused before the POST when a listed budget's category is one
        the request names), then ONE create POST.
        The POST is never retried. A 409 is ``already_has_budget``. A 403 is ``unavailable`` or
        ``access_denied``, as in ``get_budget``; any other 4xx answer (400, 422, ...) propagates
        unchanged. When no response arrived or the platform answered 5xx, the groups are read once
        to tell what happened (see the ``outcome`` of the result, or the error kind).

        Args:
            project_name: The project to give a budget.
            total_amount: Total budget, positive and finite; None when ``category_amounts`` is
                given.
            budget_duration: Period matching ``^[1-9]\\d*[smhd]$``, for example ``"30d"``.
            categories: Optional ``{category: percentage}``.
            name: Group name; defaults to the project name.
            description: Optional description; left out of the request unless given.
            category_amounts: Optional ``{category: amount}``, each amount positive and finite.

        Returns:
            ``ProjectBudgetAssignResult`` with ``outcome`` ``created``, ``created_response_lost``
            (the create failed but the group is there) or ``different_budget_exists`` (the create
            failed and another active group is there).

        Raises:
            ProjectBudgetError: ``invalid_request``, ``project_not_found``,
                ``already_has_budget`` (an active group, 409 on create, or budgets outside a
                group whose category the request names: ``has_ungrouped_budgets`` is True and
                nothing is created), ``multiple_active_groups``, ``not_found_at_read_time`` (failed
                create, nothing there, may still land) or ``outcome_unknown`` (failed create and
                failed read; ``causes`` holds both). A failed create is ``cause``. A 403 is
                ``unavailable`` or ``access_denied``, as in ``get_budget``.
            requests.exceptions.HTTPError: Failures before the create, and a create refused with
                4xx other than 403 and 409 (400, 422, ...), unchanged.
        """
        if categories and category_amounts:
            raise ProjectBudgetError(
                "invalid_request",
                "categories and category_amounts are mutually exclusive: give one of them",
            )
        if category_amounts:
            total_amount, split = resolve_amounts(category_amounts, total_amount)
            validate_assign(total_amount, budget_duration)
        else:
            validate_assign(total_amount, budget_duration)
            split = resolve_split(categories)
        self._ensure_project(project_name)
        if self._find_active(self._read_groups(project_name), project_name) is not None:
            raise _already_has_budget(project_name)
        ungrouped = self._ungrouped_budgets(project_name)
        if ungrouped and {budget.budget_category for budget in ungrouped} & set(split):
            raise ProjectBudgetError(
                "already_has_budget",
                f"project has budgets outside any budget group: {project_name}",
                project=project_name,
                has_ungrouped_budgets=True,
            )

        group_name = name if name is not None else project_name
        body: dict = {
            "project_name": project_name,
            "name": group_name,
            "total_amount": total_amount,
            "budget_duration": budget_duration,
            "categories": {category: {"pct": pct} for category, pct in split.items()},
        }
        if description is not None:
            body["description"] = description

        try:
            created = self._api.post(
                _GROUPS_PATH, dict, json_data=body, wrap_response=False
            )
            return ProjectBudgetAssignResult(
                group=ProjectBudgetGroup.model_validate(created), outcome="created"
            )
        except Exception as create_error:  # noqa: BLE001 - unanswered failures take the read path
            if _is_conflict(create_error):
                raise _already_has_budget(project_name, create_error) from create_error
            if _is_definite_refusal(create_error):
                # 400, 403, 422 ...: the platform answered and refused, nothing was created.
                raise
            return self._settle_failed_create(
                project_name,
                create_error,
                name=group_name,
                total_amount=total_amount,
                budget_duration=budget_duration,
                categories=set(split),
            )

    def _settle_failed_create(
        self,
        project_name: str,
        create_error: Exception,
        *,
        name: str,
        total_amount: float,
        budget_duration: str,
        categories: set[str],
    ) -> ProjectBudgetAssignResult:
        """One read of the groups after a failed create; never posts again."""
        try:
            groups = self._read_groups(project_name)
        except Exception as read_error:  # noqa: BLE001
            raise ProjectBudgetError(
                "outcome_unknown",
                f"outcome unknown for project {project_name}",
                project=project_name,
                cause=create_error,
                causes=[create_error, read_error],
            ) from create_error

        try:
            group = self._find_active(groups, project_name)
        except ProjectBudgetError as error:
            raise ProjectBudgetError(
                error.kind, str(error), project=project_name, cause=create_error
            ) from create_error
        if group is None:
            raise ProjectBudgetError(
                "not_found_at_read_time",
                f"not found at read time, may still land: {project_name}",
                project=project_name,
                cause=create_error,
            ) from create_error

        # Name, total, duration and category keys: the group response has no percentages to compare.
        matches = (
            group.name == name
            and group.total_amount == total_amount
            and group.budget_duration == budget_duration
            and {c.category for c in group.categories} == categories
        )
        return ProjectBudgetAssignResult(
            group=group,
            outcome="created_response_lost" if matches else "different_budget_exists",
        )

    def _ensure_project(self, project_name: str) -> None:
        """Check the name is not blank, then that the project exists.

        A 404 on the project detail read (``HTTPError`` whose ``response.status_code`` is 404)
        becomes ``ProjectBudgetError(kind="project_not_found")`` and no group call is made.
        Any other HTTP error propagates unchanged.
        """
        if not isinstance(project_name, str) or not project_name.strip():
            raise ProjectBudgetError(
                "invalid_request", "project name must be a non-empty string"
            )
        try:
            self._projects.get_project_detail(project_name)
        except requests.exceptions.HTTPError as error:
            if error.response is not None and error.response.status_code == 404:
                raise ProjectBudgetError(
                    "project_not_found",
                    f"project not found: {project_name}",
                    project=project_name,
                    cause=error,
                ) from error
            raise

    def _read_groups(self, project_name: str) -> ProjectBudgetGroupList:
        """One read of the group list (removed groups included), as models."""
        return ProjectBudgetGroupList.model_validate(self.list_by_project(project_name))

    @staticmethod
    def _find_active(
        groups: ProjectBudgetGroupList, project_name: str
    ) -> ProjectBudgetGroup | None:
        """The single active group, or None when there is none (not an error here).

        Two or more active groups raise ``multiple_active_groups`` through ``active_group``.
        """
        if not any(group.deleted_at is None for group in groups.items):
            return None
        return active_group(groups.items, project_name)

    def _resolve(self, project_name: str) -> ProjectBudgetGroup:
        """Check the project exists, then pick its single active group.

        ``no_budget`` when none, with ``has_ungrouped_budgets`` from one project-list read (see
        ``_ungrouped_budgets``); see ``_ensure_project`` for the existence check.
        """
        self._ensure_project(project_name)
        group = self._find_active(self._read_groups(project_name), project_name)
        if group is None:
            budgets = self._ungrouped_budgets(project_name)
            has_ungrouped = None if budgets is None else len(budgets) > 0
            raise _no_budget(project_name, has_ungrouped)
        return group

    def _ungrouped_budgets(self, project_name: str) -> list[ProjectBudgetItem] | None:
        """The project's listed budgets, from one project-list read, or None when undecidable.

        The platform search matches the display name, the technical name and the description, so
        the technical name is sent and the exact ``name`` match picks the project. ``None`` covers
        a read that failed in any way, a project not on the one page read, and a list without
        ``budgets`` (budget enforcement off). The error of a failed read is dropped.
        """
        try:
            page = self._projects.list_projects(
                search=project_name, per_page=100, include_budgets=True
            )
        except Exception:  # noqa: BLE001 - an unreadable list only leaves the answer undecided
            return None
        for item in page.data:
            if item.name == project_name:
                return item.budgets
        return None

    def list_by_project(self, project_name: str) -> dict:
        """List project budget groups for a given project.

        Args:
            project_name: The project name to filter by.

        Returns:
            Response dict containing ``items`` list and ``total``.
        """
        if not project_name:
            raise ValueError("project_name must be a non-empty string")
        return self._api.get(
            "/v1/admin/project-budget-groups",
            dict,
            params={"project_name": project_name},
            wrap_response=False,
        )

    def get(self, group_id: str) -> dict:
        """Get a project budget group by ID.

        Args:
            group_id: The budget group identifier

        Returns:
            Budget group data as dict
        """
        if not group_id:
            raise ValueError("group_id must be a non-empty string")
        return self._api.get(
            f"/v1/admin/project-budget-groups/{group_id}",
            dict,
            wrap_response=False,
        )

    def update(self, group_id: str, categories: dict) -> dict:
        """Update spend bucket distribution for a project budget group.

        Only the ``categories`` field may be updated via this method.
        Non-maintainer callers (project admins) may ONLY change categories;
        passing any other field will raise HTTP 403.

        Args:
            group_id: The budget group identifier
            categories: Mapping of category name to percentage, e.g.
                        ``{"platform": 60.0, "cli": 40.0}``

        Returns:
            Updated budget group data as dict
        """
        if not group_id:
            raise ValueError("group_id must be a non-empty string")
        if not categories:
            raise ValueError("categories must be a non-empty dict")
        payload = {"categories": {cat: {"pct": pct} for cat, pct in categories.items()}}
        return self._api.put(
            f"/v1/admin/project-budget-groups/{group_id}",
            dict,
            json_data=payload,
            wrap_response=False,
        )

    def _update_raw(self, group_id: str, body: dict) -> dict:
        """Update a project budget group with an arbitrary request body.

        Internal helper used by test utilities to verify field-level
        restrictions — pass any fields to check that non-allowed fields are
        rejected with HTTP 403.  Not part of the intended public API contract.

        Args:
            group_id: The budget group identifier
            body: Arbitrary JSON body for the PUT request

        Returns:
            Updated budget group data as dict
        """
        if not group_id:
            raise ValueError("group_id must be a non-empty string")
        return self._api.put(
            f"/v1/admin/project-budget-groups/{group_id}",
            dict,
            json_data=body,
            wrap_response=False,
        )

    def create(
        self,
        project_name: str,
        name: str,
        total_amount: float,
        budget_duration: str,
        categories: dict,
    ) -> dict:
        """Create a new project budget group.

        Args:
            project_name: The project this group belongs to.
            name: Human-readable name for the budget group.
            total_amount: Total budget amount (hard limit).
            budget_duration: Budget period, e.g. ``"30d"``.
            categories: Flat mapping of category name to percentage,
                        e.g. ``{"platform": 100.0}``.  Auto-wrapped to the
                        ``{"platform": {"pct": 100.0}}`` format the API expects.

        Returns:
            Created budget group data as dict (includes ``group_id`` UUID).
        """
        if not project_name:
            raise ValueError("project_name must be a non-empty string")
        if not categories:
            raise ValueError("categories must be a non-empty dict")
        payload = {
            "project_name": project_name,
            "name": name,
            "total_amount": total_amount,
            "budget_duration": budget_duration,
            "categories": {cat: {"pct": pct} for cat, pct in categories.items()},
        }
        return self._api.post(
            "/v1/admin/project-budget-groups",
            dict,
            json_data=payload,
            wrap_response=False,
        )

    def delete(self, group_id: str) -> None:
        """Delete a project budget group by its UUID.

        The server returns 204 No Content on success.

        Args:
            group_id: The UUID of the budget group to delete.
        """
        if not group_id:
            raise ValueError("group_id must be a non-empty string")
        self._api.delete(
            f"/v1/admin/project-budget-groups/{group_id}",
            dict,
            wrap_response=False,
        )
