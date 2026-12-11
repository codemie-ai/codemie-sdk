"""Project budget groups service for the CodeMie SDK."""

from urllib.parse import quote

import requests

from ..models.project_budget import (
    ProjectBudgetError,
    ProjectBudgetGroup,
    ProjectBudgetGroupList,
    ProjectBudgetMember,
    ProjectBudgetMembersResponse,
)
from ..utils import ApiRequestHandler, TokenSource
from .project import ProjectService
from .project_budget_rules import active_group

_GROUPS_PATH = "/v1/admin/project-budget-groups"
_BUDGETS_PATH = "/v1/admin/project-budgets"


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

    def get_budget(self, project_name: str) -> ProjectBudgetGroup:
        """Get the active budget group of a project.

        Raises:
            ProjectBudgetError: ``invalid_request`` (blank name, no HTTP call),
                ``project_not_found``, ``no_budget`` or ``multiple_active_groups``.
            requests.exceptions.HTTPError: Any other platform failure (403, feature off, ...),
                unchanged.
        """
        return self._resolve(project_name)

    def get_members(self, project_name: str) -> list[ProjectBudgetMember]:
        """Get the members of every category budget of the active group.

        Categories are read one at a time, in category order, and the rows are returned
        flattened. Rows with ``sync_status`` ``FAILED`` are kept.

        Raises:
            ProjectBudgetError: As ``get_budget``.
            requests.exceptions.HTTPError: Platform failures, unchanged.
        """
        group = self._resolve(project_name)
        members: list[ProjectBudgetMember] = []
        for category in group.categories:
            response = self._api.get(
                f"{_BUDGETS_PATH}/{quote(category.budget_id, safe='')}/members",
                dict,
                wrap_response=False,
            )
            members.extend(ProjectBudgetMembersResponse.model_validate(response).data)
        return members

    def remove(self, project_name: str) -> None:
        """Remove (soft-delete) the active budget group of a project.

        Afterwards the group stays in the list with ``deleted_at`` set, so a later
        ``get_budget`` reports ``no_budget``.

        Raises:
            ProjectBudgetError: As ``get_budget``.
            requests.exceptions.HTTPError: Platform failures, unchanged.
        """
        group = self._resolve(project_name)
        self._api.delete(
            f"{_GROUPS_PATH}/{quote(group.group_id, safe='')}",
            dict,
            wrap_response=False,
        )

    def _resolve(self, project_name: str) -> ProjectBudgetGroup:
        """Check the project exists, then pick its single active group.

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
        groups = ProjectBudgetGroupList.model_validate(
            self.list_by_project(project_name)
        )
        return active_group(groups.items, project_name)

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
