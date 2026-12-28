"""Workflow service implementation."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Any, Literal

import requests

from .workflow_execution import WorkflowExecutionService
from ..models.common import PaginationParams
from ..models.workflow import (
    WorkflowCreateRequest,
    WorkflowMode,
    WorkflowUpdateRequest,
    WorkflowEvaluationRequest,
    WorkflowGeneratorRequest,
    WorkflowGeneratorResponse,
    WorkflowRollbackRequest,
    WorkflowRollbackResponse,
    WorkflowVersionHistoryResponse,
    Workflow,
    WorkflowListPage,
)
from ..models.workflow_validation import (
    ContractCoverage,
    ContractIssue,
    ContractValidationError,
    WorkflowDryRunResult,
    WorkflowSaveResult,
)
from ..utils import ApiRequestHandler, TokenSource


class WorkflowService:
    """Service for managing CodeMie workflows."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the workflow service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def get_prebuilt(self) -> list[Workflow]:
        """Get list of prebuilt workflows.

        Returns:
            List of prebuilt workflow templates
        """
        return self._api.get("/v1/workflows/prebuilt", list[Workflow])

    def _save(
        self,
        method: str,
        endpoint: str,
        json_data: dict[str, Any],
        typed_errors: bool,
    ) -> dict[str, Any]:
        """Send a save or dry-run request and return the whole body.

        With ``typed_errors`` the request carries ``error_format=json``. A 400
        whose ``error.details.error_type`` is ``contract_validation`` is raised
        as ``ContractValidationError``; every other failure, or a body that
        cannot be parsed, re-raises the original error unchanged.
        """
        params = {"error_format": "json"} if typed_errors else None
        call = self._api.post if method == "post" else self._api.put
        try:
            body = call(
                endpoint,
                dict,
                json_data=json_data,
                params=params,
                wrap_response=False,
            )
        except requests.HTTPError as exc:
            typed = self._to_contract_error(exc) if typed_errors else None
            if typed is None:
                raise
            raise typed from exc
        return body

    @staticmethod
    def _to_contract_error(exc: requests.HTTPError) -> ContractValidationError | None:
        response = exc.response
        if response is None or response.status_code != 400:
            return None
        try:
            error = response.json()["error"]
            details = error["details"]
            if details["error_type"] != "contract_validation":
                return None
            coverage = details.get("coverage")
            return ContractValidationError(
                details.get("message") or error.get("message") or str(exc),
                errors=[ContractIssue.model_validate(i) for i in details["errors"]],
                warnings=[
                    ContractIssue.model_validate(i)
                    for i in details.get("warnings") or []
                ],
                coverage=ContractCoverage.model_validate(coverage)
                if coverage
                else None,
                warnings_truncated=int(details.get("warnings_truncated") or 0),
                response=response,
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            return None

    def dry_run_workflow(
        self,
        yaml_config: str,
        project: str,
        mode: WorkflowMode | None = None,
        name: str | None = None,
        description: str | None = None,
    ) -> WorkflowDryRunResult:
        """Validate a workflow configuration without saving it.

        Calls ``POST /v1/workflows/validate`` with ``error_format=json``.
        Nothing is persisted.

        Args:
            yaml_config: YAML configuration to validate
            project: Project identifier
            mode: Optional workflow mode
            name: Optional workflow name
            description: Optional workflow description

        Returns:
            WorkflowDryRunResult with ``message``, ``warnings``, ``coverage``
            and ``warnings_truncated``. It is always truthy.

        Raises:
            ContractValidationError: The configuration failed contract
                validation.
            requests.HTTPError: Any other failure. A 404 may mean the backend
                is older and has no validate endpoint.
        """
        body = {"yaml_config": yaml_config, "project": project}
        for key, value in (
            ("mode", mode),
            ("name", name),
            ("description", description),
        ):
            if value is not None:
                body[key] = value
        return WorkflowDryRunResult.model_validate(
            self._save("post", "/v1/workflows/validate", body, True) or {}
        )

    def dry_run_saved_workflow(
        self, workflow_id: str, request: WorkflowUpdateRequest
    ) -> WorkflowDryRunResult:
        """Validate an update of a saved workflow without saving it.

        Calls ``POST /v1/workflows/{workflow_id}/validate`` with
        ``error_format=json``. The request is the one ``update`` takes, and the
        backend runs the same validation an update would. Nothing is persisted.

        Args:
            workflow_id: ID of the saved workflow
            request: The proposed update; only specified fields are sent

        Returns:
            WorkflowDryRunResult with ``message``, ``warnings``, ``coverage``
            and ``warnings_truncated``. It is always truthy.

        Raises:
            ContractValidationError: The configuration failed contract
                validation.
            requests.HTTPError: Any other failure. A 404 may mean the workflow
                does not exist, or the backend is older and has no validate
                endpoint.
        """
        return WorkflowDryRunResult.model_validate(
            self._save(
                "post",
                f"/v1/workflows/{workflow_id}/validate",
                request.model_dump(exclude_none=True),
                True,
            )
            or {}
        )

    def create_workflow(
        self, request: WorkflowCreateRequest, typed_errors: bool = False
    ) -> WorkflowSaveResult:
        """Create a new workflow.

        Args:
            request: The workflow creation request containing required fields:
                    - name: Name of the workflow
                    - description: Description of the workflow
                    - project: Project identifier
                    - yaml_config: YAML configuration for the workflow
                    Optional fields with defaults:
                    - mode: WorkflowMode (defaults to SEQUENTIAL)
                    - shared: bool (defaults to False)
                    - icon_url: Optional URL for workflow icon
                    - categories: Optional list of category IDs (at most 3)
                    - conversation_starters: Optional list of suggested first
                      messages shown in a new chat (at most 4, each at most 200
                      characters after trimming)
            typed_errors: When True, send ``error_format=json`` and raise
                ``ContractValidationError`` on a contract validation rejection.

        Returns:
            WorkflowSaveResult, a dict of the saved workflow (``result["id"]``)
            with ``message``, ``warnings``, ``coverage`` and
            ``warnings_truncated`` as attributes.
        """
        return WorkflowSaveResult.from_response(
            self._save("post", "/v1/workflows", request.model_dump(), typed_errors)
        )

    def generate(
        self,
        text: str,
        llm_model: str | None = None,
        persist: bool = False,
        guardrail_ids: list[str] | None = None,
    ) -> WorkflowGeneratorResponse:
        """Generate a workflow configuration from a natural language description.

        Args:
            text: Natural language description of the desired workflow.
            llm_model: Optional LLM model to use for generation. Falls back to
                the platform default (``WORKFLOW_GENERATOR_LLM_MODEL`` or the
                global default LLM) when not provided.
            persist: When True, the generated workflow is validated
                (``WorkflowExecutor.validate_workflow``) and saved on the
                backend, and the response includes ``workflow_id``. When False
                (default), only the in-memory ``workflow_config`` is returned
                for client-side review/edit before an explicit
                ``create_workflow`` call.
            guardrail_ids: Optional guardrail IDs to attach to the generated
                workflow's guardrail assignments.

        Returns:
            WorkflowGeneratorResponse containing the generated ``workflow_config``
            and, when ``persist=True``, the created ``workflow_id``.
        """
        request = WorkflowGeneratorRequest(
            text=text,
            llm_model=llm_model,
            persist=persist,
            guardrail_ids=guardrail_ids,
        )
        return self._api.post(
            "/v1/workflows/generate",
            WorkflowGeneratorResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def update(
        self,
        workflow_id: str,
        request: WorkflowUpdateRequest,
        typed_errors: bool = False,
    ) -> WorkflowSaveResult:
        """Update an existing workflow.

        Args:
            workflow_id: ID of the workflow to update
            request: The workflow update request containing optional fields to update:
                    - name: New name for the workflow
                    - description: New description
                    - yaml_config: New YAML configuration
                    - mode: New workflow mode
                    - shared: New sharing status
                    - icon_url: New icon URL
                    - categories: New list of category IDs (at most 3); omit to keep
                      the current ones, pass [] to clear them
                    - conversation_starters: New list of suggested first messages
                      (at most 4); omit to keep the current ones, pass [] to clear them
                    Only specified fields will be updated.
            typed_errors: When True, send ``error_format=json`` and raise
                ``ContractValidationError`` on a contract validation rejection.

        Returns:
            WorkflowSaveResult, a dict of the saved workflow (``result["id"]``)
            with ``message``, ``warnings``, ``coverage`` and
            ``warnings_truncated`` as attributes.
        """
        return WorkflowSaveResult.from_response(
            self._save(
                "put",
                f"/v1/workflows/{workflow_id}",
                request.model_dump(exclude_none=True),
                typed_errors,
            )
        )

    def upload_icon(self, file_path: Path, content_type: str | None = None) -> dict:
        """Upload an image file to use as a workflow icon.

        The server accepts PNG, JPEG and SVG files up to 0.5 MB, checks that the
        file name extension and the file content match the declared type, and
        stores the file under a generated name.

        Args:
            file_path: Path of the image file to upload
            content_type: Declared MIME type of the file. Guessed from the file
                name when omitted.

        Returns:
            Dict with ``file_url``: the stored file URL to pass as ``icon_url``
            when creating or updating a workflow.

        Raises:
            requests.HTTPError: If the server rejects the file (400)
        """
        with open(file_path, "rb") as file:
            content = file.read()

        mime_type = (
            content_type
            or mimetypes.guess_type(file_path.name)[0]
            or "application/octet-stream"
        )
        return self._api.post_multipart(
            "/v1/workflows/icon",
            dict,
            files=[("file", (file_path.name, content, mime_type))],
        )

    def list(
        self,
        page: int = 0,
        per_page: int = 10,
        projects: list[str] | None = None,
        filters: dict[str, Any] | None = None,
        filter_by_user: bool = False,
    ) -> list[Workflow]:
        """List workflows with filtering and pagination support.

        Args:
            page: Page number (0-based). Must be >= 0. Defaults to 0.
            per_page: Number of items per page. Must be > 0. Defaults to 10.
            projects: Optional projects to filter by.
            filters: Optional filters to apply. Should be a dictionary with filter criteria.

        Returns:
            List of Workflow objects containing workflow information and pagination metadata.

        """

        params = PaginationParams(page=page, per_page=per_page).to_dict()

        if projects:
            params["project"] = projects
        if filters:
            params["filters"] = json.dumps(filters)

        params["filter_by_user"] = filter_by_user

        return self._api.get("/v1/workflows", list[Workflow], params=params)

    def list_page(
        self,
        page: int = 0,
        per_page: int = 10,
        filters: dict[str, Any] | None = None,
        scope: Literal["marketplace"] | None = None,
        filter_by_user: bool = False,
    ) -> WorkflowListPage:
        """Get one page of the workflows list with its pagination.

        Args:
            page: Page number (0-based)
            per_page: Number of items per page
            filters: Optional filters to apply (sent as a JSON object). To filter by
                project pass ``{"project": [...]}`` here; the endpoint has no separate
                project parameter.
            scope: ``"marketplace"`` for the marketplace list; omitted means the
                workflows visible to the user
            filter_by_user: Only workflows created by the current user

        Returns:
            WorkflowListPage with ``data`` and ``pagination`` (``total``, ``pages``)
        """
        params = PaginationParams(page=page, per_page=per_page).to_dict()
        if filters:
            params["filters"] = json.dumps(filters)
        if scope is not None:
            params["scope"] = scope
        params["filter_by_user"] = filter_by_user

        return self._api.get(
            "/v1/workflows", WorkflowListPage, params=params, wrap_response=False
        )

    def get(self, workflow_id: str) -> Workflow:
        """Get workflow by ID.

        Args:
            workflow_id: The ID of the workflow to retrieve.

        Returns:
            Workflow object containing the workflow information.

        Raises:
            ApiError: If the workflow is not found or other API errors occur.
        """
        return self._api.get(f"/v1/workflows/id/{workflow_id}", Workflow)

    def delete(self, workflow_id: str) -> dict:
        """Delete a workflow by ID.

        Args:
            workflow_id: ID of the workflow to delete

        Returns:
            Deletion confirmation
        """
        return self._api.delete(f"/v1/workflows/{workflow_id}", dict)

    def run(
        self,
        workflow_id: str,
        user_input: str | None = None,
        file_name: str | None = None,
        session_id: str | None = None,
        propagate_headers: bool = False,
        headers: dict[str, str] | None = None,
        tags: list[str] | None = None,
        file_names: list[str] | None = None,
        attributes: dict[str, str] | None = None,
        disable_cache: bool | None = None,
    ) -> dict:
        """Run a workflow with optional input parameters.

        Args:
            workflow_id: ID of the workflow to run
            user_input: Optional user input for the workflow execution
            file_name: Optional file name for the workflow execution
            session_id: Optional session identifier for Langfuse tracing. If not provided, execution_id will be used.
            propagate_headers: Enable propagation of X-* HTTP headers to MCP servers
            headers: Optional additional HTTP headers (e.g., X-* for MCP propagation)
            tags: Optional tags to attach to the workflow execution trace in Langfuse.
            file_names: Optional list of file references provided as inputs to the run.
            attributes: Optional analytics labels (string keys and values) fixed for this execution.
            disable_cache: Turn provider prompt caching off for the workflow's agent LLM calls.
                Not sent when None, so the server default (false) applies.

        Returns:
            dict: Created workflow execution details
        """
        return self.executions(workflow_id).create(
            user_input=user_input,
            file_name=file_name,
            file_names=file_names,
            session_id=session_id,
            propagate_headers=propagate_headers,
            headers=headers,
            tags=tags,
            attributes=attributes,
            disable_cache=disable_cache,
        )

    def evaluate(self, workflow_id: str, request: WorkflowEvaluationRequest) -> dict:
        """Evaluate a workflow with a dataset.

        Args:
            workflow_id: ID of the workflow to evaluate
            request: Evaluation request details

        Returns:
            Evaluation results
        """
        return self._api.post(
            f"/v1/workflows/{workflow_id}/evaluate",
            dict,
            json_data=request.model_dump(exclude_none=True),
        )

    def publish(self, workflow_id: str, categories: list[str] | None = None) -> dict:
        """Publish a workflow to the marketplace, setting ``is_global=True``.

        Args:
            workflow_id: ID of the workflow to publish
            categories: Optional list of category IDs for marketplace classification

        Returns:
            Publication confirmation
        """
        body = {}
        if categories:
            body["categories"] = categories
        return self._api.post(
            f"/v1/workflows/{workflow_id}/marketplace/publish",
            dict,
            json_data=body if body else None,
        )

    def marketplace_validate(self, workflow_id: str) -> dict:
        """Validate a workflow before publishing to the marketplace.

        Surfaces the credential/warning review for the pending publish without
        changing ``is_global``.

        Args:
            workflow_id: ID of the workflow to validate

        Returns:
            Validation result, including any credential warnings
        """
        return self._api.post(
            f"/v1/workflows/{workflow_id}/marketplace/publish/validate", dict
        )

    def unpublish(self, workflow_id: str) -> dict:
        """Unpublish a workflow from the marketplace, setting ``is_global=False``.

        Args:
            workflow_id: ID of the workflow to unpublish

        Returns:
            Unpublication confirmation
        """
        return self._api.post(
            f"/v1/workflows/{workflow_id}/marketplace/unpublish", dict
        )

    def list_versions(
        self,
        workflow_id: str,
        page: int | None = None,
        per_page: int | None = None,
    ) -> WorkflowVersionHistoryResponse:
        """List the saved revisions of a workflow, newest first.

        ``page`` and ``per_page`` are sent as given and validated by the API; when
        omitted the API returns its default first page.

        Args:
            workflow_id: ID of the workflow
            page: Optional 0-based page number
            per_page: Optional page size

        Returns:
            One page of revisions, each carrying its absolute ``revision_index``,
            and the ``total_revisions`` count of the full history
        """
        params: dict[str, Any] = {}
        if page is not None:
            params["page"] = page
        if per_page is not None:
            params["per_page"] = per_page
        return self._api.get(
            f"/v1/workflows/{workflow_id}/versions",
            WorkflowVersionHistoryResponse,
            params=params or None,
            wrap_response=False,
        )

    def rollback(
        self,
        workflow_id: str,
        revision_index: int,
        change_notes: str | None = None,
    ) -> dict:
        """Restore a workflow's configuration from an earlier revision.

        The displaced configuration is recorded as a new revision, so a rollback
        adds one entry to the history. The response carries ``disabled_mcp_servers``:
        any link whose catalogue entry is unavailable is disabled instead of
        blocking the rollback.

        The backend's wrapper model serializes with ``alias_generator=to_camel``, so
        the raw JSON carries ``disabledMcpServers`` even though each entry's own
        fields stay snake_case; this method normalizes the top-level key back to
        ``disabled_mcp_servers`` before returning, so callers never see the
        backend's camelCase quirk.

        Args:
            workflow_id: ID of the workflow
            revision_index: Absolute 0-based position of the target revision, as
                reported by ``list_versions``
            change_notes: Optional note stored with the new revision (max 1000 characters)

        Returns:
            The API confirmation message plus ``disabled_mcp_servers`` (snake_case)
        """
        request = WorkflowRollbackRequest(
            revision_index=revision_index, change_notes=change_notes
        )
        raw = self._api.post(
            f"/v1/workflows/{workflow_id}/versions/rollback",
            dict,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )
        return WorkflowRollbackResponse.model_validate(raw).model_dump()

    def executions(self, workflow_id: str) -> WorkflowExecutionService:
        """Get workflow execution service for the specified workflow.

        Args:
            workflow_id: ID of the workflow to manage executions for

        Returns:
            WorkflowExecutionService instance configured for the specified workflow
        """
        return WorkflowExecutionService(self._api, workflow_id)
