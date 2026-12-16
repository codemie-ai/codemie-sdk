"""Admin service implementation."""

from urllib.parse import quote

from ..models.admin import (
    AdminLLMModel,
    AdminUserListItem,
    AdminUserListResponse,
    ApplicationCreateRequest,
    ApplicationCreateResponse,
    ApplicationsListResponse,
    GlobalDefaultLLMModel,
    LLMModelStatusBulkItem,
    LLMModelRetireResult,
    LLMModelStatusBulkResult,
    LLMModelStatusUpdate,
    LocalUserCreateRequest,
    LocalUserDetail,
    WorkflowMcpRowsResyncResponse,
)
from ..models.llm import ModelStatus
from ..utils import ApiRequestHandler, TokenSource


class AdminService:
    """Service for managing CodeMie applications/projects."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the admin service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def list_applications(self, project_name: str | None = None) -> list[str]:
        """Get list of all applications/projects.

        Args:
            project_name: Optional project name to filter by

        Returns:
            List of application names
        """
        params = {}
        if project_name:
            params["search"] = project_name

        response = self._api.get(
            "/v1/admin/applications",
            ApplicationsListResponse,
            params=params if params else None,
        )
        # Return plain names for backward compatibility with callers
        return [app.name for app in response.applications]

    def create_application(self, request: ApplicationCreateRequest) -> str:
        """Create a new application/project.

        Args:
            request: Application creation request

        Returns:
            Created application name
        """
        response = self._api.post(
            "/v1/admin/application",
            ApplicationCreateResponse,
            json_data=request.model_dump(exclude_none=True),
        )
        return response.message

    def create_local_user(
        self,
        email: str,
        username: str,
        password: str,
        name: str | None = None,
        is_admin: bool = False,
        is_maintainer: bool = False,
    ) -> LocalUserDetail:
        """Create a user via the admin API (local auth mode only).

        Args:
            email: User email address
            username: Username (3-50 chars)
            password: Initial password
            name: Optional display name
            is_admin: Grant admin role
            is_maintainer: Grant maintainer role

        Returns:
            Created user details
        """
        request = LocalUserCreateRequest(
            email=email,
            username=username,
            password=password,
            name=name,
            is_admin=is_admin,
            is_maintainer=is_maintainer,
        )
        return self._api.post(
            "/v1/admin/users",
            LocalUserDetail,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def list_users(
        self,
        search: str | None = None,
        page: int = 0,
        per_page: int = 20,
    ) -> list[AdminUserListItem]:
        """List users via the admin API.

        Args:
            search: Search string matched against email, username, name
            page: 0-indexed page number
            per_page: Page size

        Returns:
            List of user items
        """
        params: dict = {"page": page, "per_page": per_page}
        if search:
            params["search"] = search
        response = self._api.get(
            "/v1/admin/users",
            AdminUserListResponse,
            params=params,
            wrap_response=False,
        )
        return response.users

    def delete_user(self, user_id: str) -> None:
        """Deactivate (soft-delete) a user via the admin API.

        Args:
            user_id: ID of the user to deactivate
        """
        self._api.delete(
            f"/v1/admin/users/{user_id}",
            dict,
            wrap_response=False,
        )

    def list_llm_model_statuses(self) -> list[AdminLLMModel]:
        """List the chat and embedding models an administrator can manage.

        Models the provider reports as unavailable are not listed.

        Returns:
            Models with their persisted status
        """
        return self._api.get("/v1/admin/llm/status", list[AdminLLMModel])

    def set_llm_model_status(
        self, base_name: str, status: ModelStatus | str
    ) -> LLMModelStatusUpdate:
        """Set the status of one model.

        Args:
            base_name: Base name of the model
            status: New status: enabled, disabled or deprecated

        Returns:
            The base name and the status that was stored
        """
        return self._api.put(
            f"/v1/admin/llm/{quote(base_name, safe='')}/status",
            LLMModelStatusUpdate,
            json_data={"status": ModelStatus(status).value},
        )

    def bulk_set_llm_model_statuses(
        self, updates: list[LLMModelStatusBulkItem]
    ) -> LLMModelStatusBulkResult:
        """Set the status of several models in one call.

        Every item is processed on its own: one failing item does not stop the
        others, and its error is reported in the result.

        Args:
            updates: Up to 100 items, each with a different base name

        Returns:
            Totals and the per-item results
        """
        return self._api.post(
            "/v1/admin/llm/status/bulk",
            LLMModelStatusBulkResult,
            json_data={"updates": [item.model_dump() for item in updates]},
        )

    def retire_llm_model(
        self, base_name: str, target_model: str
    ) -> LLMModelRetireResult:
        """Retire a Deprecated model and move its assets to a replacement model.

        Assistants, assistant configurations and workflows that use the model are
        moved to ``target_model``, and the model status becomes ``retired``, in one
        transaction. A retired model's status cannot be changed afterwards.

        Args:
            base_name: Base name of a Deprecated chat model
            target_model: Base name of an Enabled chat model that receives the assets

        Returns:
            How many assistants, configurations and workflows were moved or skipped
        """
        return self._api.post(
            f"/v1/admin/llm/{quote(base_name, safe='')}/retire",
            LLMModelRetireResult,
            json_data={"target_model": target_model},
        )

    def reload_llm_models(self) -> str | None:
        """Reload the models from the LLM proxy without restarting the platform.

        Makes models added to or removed from the proxy known to the platform. Admins
        only. Each platform instance keeps its own model list, so one call reloads the
        instance that served it.

        Returns:
            The message of the response, None when it carries none
        """
        response = self._api.get("/v1/admin/llm/reload", dict, wrap_response=False)
        return (response or {}).get("message")

    def get_global_default_llm_model(self) -> GlobalDefaultLLMModel:
        """Get the global default model: the saved choice and the effective one."""
        return self._api.get(
            "/v1/admin/llm/default", GlobalDefaultLLMModel, wrap_response=False
        )

    def set_global_default_llm_model(self, base_name: str) -> GlobalDefaultLLMModel:
        """Save a model as the global default.

        Args:
            base_name: Base name of a model that is enabled and available

        Returns:
            The global default after the change
        """
        return self._api.put(
            "/v1/admin/llm/default",
            GlobalDefaultLLMModel,
            json_data={"base_name": base_name},
            wrap_response=False,
        )

    def reset_global_default_llm_model(self) -> GlobalDefaultLLMModel:
        """Remove the saved global default so the configured one applies again.

        Returns:
            The global default after the reset
        """
        result = self._api.delete(
            "/v1/admin/llm/default", GlobalDefaultLLMModel, wrap_response=False
        )
        if result is None:
            # The platform may answer 204 No Content; read the state back instead.
            return self.get_global_default_llm_model()
        return result

    def resync_workflow_mcp_rows(
        self, dry_run: bool = True
    ) -> WorkflowMcpRowsResyncResponse:
        """Rebuild the MCP server rows of every stored workflow and audit them.

        Admins and maintainers only. Only workflows whose rows differ from the stored
        workflow are rewritten, so a repeated call is harmless. With ``dry_run=True``
        nothing is written and ``rewritten`` is the number a real run would rewrite.
        The platform refuses the call with 409 while another re-sync is running.

        Note: the SDK defaults to ``dry_run=True`` while the endpoint defaults to
        ``False``, so a call without arguments only reports. Pass ``dry_run=False``
        to write the rows::

            report = client.admin.resync_workflow_mcp_rows(dry_run=True)
            result = client.admin.resync_workflow_mcp_rows(dry_run=False)

        Args:
            dry_run: Report only, write nothing (default True; pass False to write)

        Returns:
            The re-sync counters and the audit result
        """
        return self._api.post(
            "/v1/admin/workflows/resync-mcp-rows",
            WorkflowMcpRowsResyncResponse,
            params={"dry_run": str(dry_run).lower()},
            wrap_response=False,
        )
