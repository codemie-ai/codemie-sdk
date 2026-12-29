"""MCPConfigs service — Settings > MCPs management (global catalog entries)."""

from typing import Literal

from ..models.mcp_config import (
    MCPConfigCloneRequest,
    MCPConfigCreateRequest,
    MCPConfigListResponse,
    MCPConfigResponse,
    MCPConfigUpdateRequest,
)
from ..utils import ApiRequestHandler, TokenSource


class MCPConfigsService:
    """Service for managing global MCP server configurations (Settings > MCPs management)."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def create(self, request: MCPConfigCreateRequest) -> MCPConfigResponse:
        """Create a new global MCP configuration entry.

        Args:
            request: MCPConfigCreateRequest with name, config, etc.

        Returns:
            Created MCPConfigResponse with id and metadata.
        """
        return self._api.post(
            "/v1/mcp-configs",
            MCPConfigResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def get(self, config_id: str) -> MCPConfigResponse:
        """Retrieve a single global MCP configuration by ID.

        Args:
            config_id: The MCP config entry ID.

        Returns:
            MCPConfigResponse.
        """
        return self._api.get(
            f"/v1/mcp-configs/{config_id}",
            MCPConfigResponse,
            wrap_response=False,
        )

    def list(
        self,
        page: int = 0,
        per_page: int = 20,
        search: str | None = None,
        sort_by_usage: Literal["asc", "desc"] | None = None,
    ) -> list[MCPConfigResponse]:
        """List global MCP configuration entries.

        Args:
            page: 0-indexed page number.
            per_page: Items per page (max 100).
            search: Optional search string.
            sort_by_usage: ``"desc"`` or ``"asc"`` orders by linked assistants + skills +
                workflows, ties by name. Honoured for admins and maintainers only; other
                users get name order.

        Returns:
            List of MCPConfigResponse.
        """
        return self.list_page(
            page=page, per_page=per_page, search=search, sort_by_usage=sort_by_usage
        ).configs

    def list_page(
        self,
        page: int = 0,
        per_page: int = 20,
        search: str | None = None,
        sort_by_usage: Literal["asc", "desc"] | None = None,
        is_public: bool | None = None,
        active_only: bool | None = None,
        category: str | None = None,
        sort_by: Literal["name"] | None = None,
        sort_order: Literal["asc", "desc"] | None = None,
    ) -> MCPConfigListResponse:
        """List global MCP configuration entries as one page with its total.

        Args:
            page: 0-indexed page number.
            per_page: Items per page (max 100).
            search: Optional search string (name and description).
            sort_by_usage: ``"desc"`` or ``"asc"`` orders by linked assistants + skills +
                workflows, ties by name. Honoured for admins and maintainers only; other
                users get name order.
            is_public: Optional public/private filter.
            active_only: Only active configurations (the server default is True).
            category: Optional category filter, applied by the server so ``total``
                counts only that category.
            sort_by: Optional sort key; ``"name"`` orders by name, case-insensitively,
                ties by id. Without it the server orders by name in code-point order.
            sort_order: ``"asc"`` or ``"desc"`` (the server default is ``"asc"``);
                ignored by the server without ``sort_by``. ``sort_by_usage`` wins over both.

        Returns:
            MCPConfigListResponse with ``configs``, ``total``, ``page`` and ``per_page``.
            The linked counts on the returned configs are None for users who are not
            admins or maintainers, when counting fails, and on older backends that do
            not return them.
        """
        params: dict = {"page": page, "per_page": per_page}
        if search:
            params["search"] = search
        if sort_by_usage is not None:
            params["sort_by_usage"] = sort_by_usage
        if is_public is not None:
            params["is_public"] = is_public
        if active_only is not None:
            params["active_only"] = active_only
        if category is not None:
            params["category"] = category
        if sort_by is not None:
            params["sort_by"] = sort_by
        if sort_order is not None:
            params["sort_order"] = sort_order

        return self._api.get(
            "/v1/mcp-configs",
            MCPConfigListResponse,
            params=params,
            wrap_response=False,
        )

    def clone(
        self, config_id: str, request: MCPConfigCloneRequest
    ) -> MCPConfigResponse:
        """Create a new global MCP configuration from a clone form payload (admin only).

        ``is_public`` and ``is_system`` are always copied from the source configuration.
        An unchanged ``client_secret`` is carried over from the source.

        Args:
            config_id: ID of the source MCP config entry.
            request: MCPConfigCloneRequest with the (possibly edited) parameters of the clone.

        Returns:
            The newly created MCPConfigResponse.
        """
        return self._api.post(
            f"/v1/mcp-configs/{config_id}/clone",
            MCPConfigResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def update(
        self, config_id: str, request: MCPConfigUpdateRequest
    ) -> MCPConfigResponse:
        """Update a global MCP configuration (admin only).

        Only the fields set on the request are sent.

        Args:
            config_id: The MCP config entry ID to update.
            request: MCPConfigUpdateRequest with the fields to change.

        Returns:
            Updated MCPConfigResponse.
        """
        return self._api.put(
            f"/v1/mcp-configs/{config_id}",
            MCPConfigResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def delete(self, config_id: str) -> dict:
        """Delete a global MCP configuration entry.

        Args:
            config_id: The MCP config entry ID to delete.

        Returns:
            The response body, e.g. ``{"status": "deleted", "id": config_id}``.

        Raises:
            requests.HTTPError: With status 409 when an enabled assistant, skill or
                workflow still uses the configuration (custom copies count as users).
                This surfaces as ``requests.HTTPError``, not ``ApiError``; read
                ``e.response.status_code`` and ``e.response.json()``. The body is
                ``{"error": {"message": ..., "details": {...}, "help": ...}}``, where
                ``details`` holds the per-type counts of linked assets:
                ``linked_assistants_count``, ``linked_skills_count`` and
                ``linked_workflows_count``. All three are None when a concurrent change
                stopped the delete; nothing was deleted, so retry it. Older backends
                send ``details`` as a plain string instead of counts.
        """
        return self._api.delete(
            f"/v1/mcp-configs/{config_id}",
            dict,
            wrap_response=False,
        )
