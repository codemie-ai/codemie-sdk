"""Assistant service implementation."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Union, Any, Literal, Optional, Dict
from pydantic import BaseModel
from copy import deepcopy

import requests
import mimetypes

from ..models.assistant import (
    Assistant,
    AssistantCreateRequest,
    AssistantUpdateRequest,
    AssistantCreateResponse,
    AssistantUpdateResponse,
    BuiltinSubagent,
    MCPServerCheckRequest,
    MCPServerCheckResponse,
    MCPServerDetails,
    ToolKitDetails,
    AssistantChatRequest,
    VirtualAssistantChatRequest,
    BaseModelResponse,
    AssistantBase,
    AssistantListPage,
    FullAssistantListPage,
    Context,
    ExportAssistantPayload,
    AssistantEvaluationRequest,
    ReactionRequest,
    ToolCallResumeRequest,
    AssistantProjectFeature,
    AssistantProjectMappingListResponse,
    AssistantProjectMappingRequest,
    SubAssistantPublishSettings,
)
from ..models.common import PaginationParams
from ..models.conversation import BaseResponse, ConversationMetrics
from ..streaming import DEFAULT_READ_TIMEOUT, SseStream, open_sse_stream, sse_headers
from ..utils import ApiRequestHandler, TokenSource
from ..utils.payload import without_none


class AssistantService:
    """Service for managing CodeMie assistants."""

    def __init__(self, api_domain: str, token: TokenSource, verify_ssl: bool = True):
        """Initialize the assistant service.

        Args:
            api_domain: Base URL for the CodeMie API
            token: Authentication token
            verify_ssl: Whether to verify SSL certificates
        """
        self._api = ApiRequestHandler(api_domain, token, verify_ssl)

    def list(
        self,
        minimal_response: bool = True,
        scope: Literal["visible_to_user", "marketplace"] = "visible_to_user",
        page: int = 0,
        per_page: int = 12,
        filters: dict[str, Any] | None = None,
        sort_by: str | None = None,
        sort_order: str = "desc",
    ) -> list[Assistant | AssistantBase]:
        """Get list of available assistants.

        Args:
            minimal_response: Whether to return minimal assistant info
            scope: Visibility scope of assistants to retrieve
            page: Page number for pagination
            per_page: Number of items per page
            filters: Optional filters to apply
            sort_by: Sort field; one of "usage", "likes", "dislikes", "name". None = default ordering.
            sort_order: Sort direction; "asc" or "desc" (default "desc"). Only used when sort_by is set.

        Returns:
            List of assistants matching the criteria
        """
        params = PaginationParams(page=page, per_page=per_page).to_dict()
        params["scope"] = scope
        params["minimal_response"] = minimal_response
        if filters:
            params["filters"] = json.dumps(filters)
        if sort_by is not None:
            params["sort_by"] = sort_by
            params["sort_order"] = sort_order

        model = AssistantBase if minimal_response else Assistant
        return self._api.get("/v1/assistants", list[model], params=params)

    def list_page(
        self,
        scope: Literal["visible_to_user", "marketplace"] = "visible_to_user",
        page: int = 0,
        per_page: int = 12,
        filters: dict[str, Any] | None = None,
        sort_by: str | None = None,
        sort_order: str = "desc",
        minimal_response: bool = True,
    ) -> AssistantListPage:
        """Get one page of the assistants list with its pagination.

        Args:
            scope: Visibility scope of assistants to retrieve
            page: Page number for pagination
            per_page: Number of items per page
            filters: Optional filters to apply (sent as a JSON object)
            sort_by: Sort field; one of "usage", "likes", "dislikes", "name". None = default ordering.
            sort_order: Sort direction; "asc" or "desc" (default "desc"). Only used when sort_by is set.
            minimal_response: Return minimal entries (``AssistantBase``); False returns
                full ``Assistant`` entries

        Returns:
            AssistantListPage with ``data`` and ``pagination`` (``total``, ``pages``)
        """
        params = PaginationParams(page=page, per_page=per_page).to_dict()
        params["scope"] = scope
        params["minimal_response"] = minimal_response
        if filters:
            params["filters"] = json.dumps(filters)
        if sort_by is not None:
            params["sort_by"] = sort_by
            params["sort_order"] = sort_order

        model = AssistantListPage if minimal_response else FullAssistantListPage
        return self._api.get(
            "/v1/assistants", model, params=params, wrap_response=False
        )

    def get(self, assistant_id: str) -> Assistant:
        """Get assistant by ID.

        Args:
            assistant_id: ID of the assistant to retrieve

        Returns:
            Assistant details
        """
        return self._api.get(f"/v1/assistants/id/{assistant_id}", Assistant)

    def get_by_slug(self, slug: str) -> Assistant:
        """Get assistant by slug.

        Args:
            slug: Slug of the assistant to retrieve

        Returns:
            Assistant details
        """
        return self._api.get(f"/v1/assistants/slug/{slug}", Assistant)

    def get_conversation_metrics(self, conversation_id: str) -> ConversationMetrics:
        """Get token and cost totals of a conversation with an assistant or a workflow.

        Args:
            conversation_id: ID of the conversation

        Returns:
            Conversation totals; the Headroom fields are set only when Headroom saved
            tokens in the conversation
        """
        return self._api.get(
            f"/v1/assistants/metrics/{conversation_id}",
            ConversationMetrics,
            wrap_response=False,
        )

    def create(self, request: AssistantCreateRequest) -> AssistantCreateResponse:
        """Create a new assistant.

        Args:
            request: Assistant creation request

        Returns:
            AssistantCreateResponse with assistant_id and optional validation results
        """
        return self._api.post(
            "/v1/assistants",
            AssistantCreateResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def update(
        self, assistant_id: str, request: AssistantUpdateRequest
    ) -> AssistantUpdateResponse:
        """Update an existing assistant.

        Args:
            assistant_id: ID of the assistant to update
            request: Assistant update request

        Returns:
            AssistantUpdateResponse with optional validation results
        """
        payload = request.model_dump(exclude_none=True)
        if "hide_tool_outputs" not in request.model_fields_set:
            # Don't overwrite the stored value with the model default on update.
            payload.pop("hide_tool_outputs", None)
        if "effort" in request.model_fields_set and request.effort is None:
            # exclude_none drops it; send an explicit null so the stored effort is cleared.
            payload["effort"] = None
        return self._api.put(
            f"/v1/assistants/{assistant_id}",
            AssistantUpdateResponse,
            json_data=payload,
        )

    def get_tools(self) -> list[ToolKitDetails]:
        """Get list of available tools.

        Returns:
            List of available tool kits
        """
        return self._api.get(
            "/v1/assistants/tools", list[ToolKitDetails], wrap_response=False
        )

    def test_mcp_server(
        self, mcp_server: MCPServerDetails, assistant_id: str | None = None
    ) -> MCPServerCheckResponse:
        """Test whether an MCP server configuration works.

        Calls POST /v1/assistants/mcp/test.

        Args:
            mcp_server: MCP server configuration to test
            assistant_id: Saved assistant whose stored MCP server supplies the values of
                masked secrets; requires write access to that assistant

        Returns:
            MCPServerCheckResponse with ``success`` and the tester's ``message``
        """
        request = MCPServerCheckRequest(
            mcp_server=mcp_server, assistant_id=assistant_id
        )
        return self._api.post(
            "/v1/assistants/mcp/test",
            MCPServerCheckResponse,
            json_data=request.model_dump(exclude_none=True),
            wrap_response=False,
        )

    def get_mcp_tools(
        self, mcp_server: MCPServerDetails, assistant_id: str | None = None
    ) -> list[ToolKitDetails]:
        """List the tools an MCP server exposes.

        Calls POST /v1/assistants/mcp_tools, with ``assistant_id`` as a query parameter
        when given.

        Args:
            mcp_server: MCP server configuration to read the tools from
            assistant_id: Saved assistant whose stored MCP server supplies the values of
                masked secrets; requires write access to that assistant

        Returns:
            List holding the MCP toolkit with the server's tools
        """
        params = {"assistant_id": assistant_id} if assistant_id else None
        return self._api.post(
            "/v1/assistants/mcp_tools",
            list[ToolKitDetails],
            json_data=mcp_server.model_dump(exclude_none=True),
            params=params,
            wrap_response=False,
        )

    def get_context(
        self, project_name: str, completed_only: bool = False
    ) -> list[Context]:
        """Get list of available contexts.

        Args:
            project_name: Name of the project to retrieve context for
            completed_only: When true, return only datasources that finished indexing

        Returns:
            All available assistants context
        """
        params = {"project_name": project_name}
        if completed_only:
            params["completed_only"] = "true"
        return self._api.get("/v1/assistants/context", list[Context], params=params)

    def get_builtin_subagents(self) -> list[BuiltinSubagent]:
        """Get list of available built-in subagents.

        Returns:
            List of built-in subagent catalog entries
        """
        return self._api.get(
            "/v1/assistants/builtin_subagents",
            list[BuiltinSubagent],
            wrap_response=False,
        )

    def delete(self, assistant_id: str) -> dict:
        """Delete an assistant by ID.

        Args:
            assistant_id: ID of the assistant to delete

        Returns:
            Deletion confirmation
        """
        return self._api.delete(f"/v1/assistants/{assistant_id}", dict)

    def get_prebuilt(self) -> list[Assistant]:
        """Get list of prebuilt assistants.

        Returns:
            List of prebuilt assistants
        """
        return self._api.get("/v1/assistants/prebuilt", list[Assistant])

    def get_prebuilt_by_slug(self, slug: str) -> Assistant:
        """Get prebuilt assistant by slug.

        Args:
            slug: Slug of the prebuilt assistant to retrieve

        Returns:
            Prebuilt assistant details
        """
        return self._api.get(f"/v1/assistants/prebuilt/{slug}", Assistant)

    def list_versions(
        self, assistant_id: str, page: int = 0, per_page: int | None = None
    ):
        """List assistant versions.

        Args:
            assistant_id: Assistant identifier
            page: Page number for pagination
            per_page: Items per page (optional). If not provided, backend defaults are used.

        Returns:
            List of AssistantVersion objects
        """

        params: dict[str, Any] = {"page": page}
        if per_page is not None:
            params["per_page"] = per_page
        from ..models.assistant import AssistantVersion

        raw = self._api.get(
            f"/v1/assistants/{assistant_id}/versions",
            dict,
            params=params,
            wrap_response=False,
        )
        items = []
        if isinstance(raw, list):
            items = raw
        elif isinstance(raw, dict):
            items = raw.get("data") or raw.get("versions") or []
        else:
            items = []
        return [AssistantVersion.model_validate(it) for it in items]

    def get_version(self, assistant_id: str, version_number: int):
        """Get a specific assistant version by number.

        Args:
            assistant_id: Assistant identifier
            version_number: Version number to retrieve

        Returns:
            AssistantVersion object
        """
        from ..models.assistant import AssistantVersion

        raw = self._api.get(
            f"/v1/assistants/{assistant_id}/versions/{version_number}", AssistantVersion
        )
        if isinstance(raw, dict):
            return AssistantVersion.model_validate(raw)
        return raw

    def compare_versions(self, assistant_id: str, v1: int, v2: int) -> dict[str, Any]:
        """Compare two assistant versions and return diff summary.

        Args:
            assistant_id: Assistant identifier
            v1: First version number
            v2: Second version number

        Returns:
            Generic dictionary with comparison result (diff, summary, etc.)
        """
        return self._api.get(
            f"/v1/assistants/{assistant_id}/versions/{v1}/compare/{v2}",
            dict,
        )

    def rollback_to_version(
        self, assistant_id: str, version_number: int, change_notes: str | None = None
    ) -> dict:
        """Rollback assistant to a specific version. Creates a new version mirroring target.

        Args:
            assistant_id: Assistant identifier
            version_number: Target version to rollback to
            change_notes: Optional description of why rollback is performed

        Returns:
            Backend response (dict)
        """
        payload: dict[str, Any] = {}
        if change_notes:
            payload["change_notes"] = change_notes
        try:
            return self._api.post(
                f"/v1/assistants/{assistant_id}/versions/{version_number}/rollback",
                dict,
                json_data=payload,
            )
        except requests.HTTPError as err:
            try:
                assistant = self.get(assistant_id)
                version = self.get_version(assistant_id, version_number)

                update_req = AssistantUpdateRequest(
                    name=assistant.name,
                    description=assistant.description or "",
                    system_prompt=version.system_prompt,
                    project=assistant.project,
                    llm_model_type=version.llm_model_type or assistant.llm_model_type,
                    temperature=version.temperature
                    if hasattr(version, "temperature")
                    else assistant.temperature,
                    top_p=version.top_p
                    if hasattr(version, "top_p")
                    else assistant.top_p,
                    context=version.context
                    if hasattr(version, "context")
                    else assistant.context,
                    toolkits=version.toolkits
                    if hasattr(version, "toolkits")
                    else assistant.toolkits,
                    disabled_context_tools=version.disabled_context_tools
                    if hasattr(version, "disabled_context_tools")
                    else assistant.disabled_context_tools,
                    shared=assistant.shared,
                    is_react=assistant.is_react,
                    is_global=assistant.is_global,
                    slug=assistant.slug,
                    mcp_servers=version.mcp_servers
                    if hasattr(version, "mcp_servers")
                    else assistant.mcp_servers,
                    assistant_ids=version.assistant_ids
                    if hasattr(version, "assistant_ids")
                    else assistant.assistant_ids,
                    skill_ids=assistant.skill_ids
                    if version.skill_ids is None
                    else version.skill_ids,
                )
                update_resp = self.update(assistant_id, update_req)
                resp = update_resp.model_dump()
                resp["_rollback_fallback"] = True
                resp["_target_version"] = version_number
                if change_notes:
                    resp["change_notes"] = change_notes
                return resp
            except Exception:
                raise err

    def chat(
        self,
        assistant_id: str,
        request: AssistantChatRequest,
        headers: dict[str, str] | None = None,
    ) -> Union[requests.Response, BaseModelResponse]:
        """Send a chat request to an assistant.

        Args:
            assistant_id: ID of the assistant to chat with
            request: Chat request details
            headers: Optional additional HTTP headers (e.g., X-* for MCP propagation)

        Returns:
            Chat response or streaming response
        """
        pydantic_schema = None
        if (
            request.output_schema is not None
            and inspect.isclass(request.output_schema)
            and issubclass(request.output_schema, BaseModel)
        ):
            pydantic_schema = deepcopy(request.output_schema)
            request.output_schema = request.output_schema.model_json_schema()

        response = self._api.post(
            f"/v1/assistants/{assistant_id}/model",
            BaseModelResponse,
            json_data=request.model_dump(exclude_none=True, by_alias=True),
            stream=request.stream,
            extra_headers=headers,
        )
        if not request.stream and pydantic_schema:
            # we do conversion to the BaseModel here because self._parse_response don't see actual request model,
            # where reflected desired output format for structured output
            response.generated = pydantic_schema.model_validate(response.generated)

        return response

    def chat_sse(
        self,
        assistant_id: str,
        request: AssistantChatRequest,
        headers: dict[str, str] | None = None,
        timeout: float | tuple[float, float] | None = DEFAULT_READ_TIMEOUT,
    ) -> SseStream:
        """Send a chat request and read the answer as Server-Sent Events.

        The request is sent before this method returns, so a refusal raises here.
        The given request is not changed; the body is sent with ``stream=True`` and
        ``stream_format="sse"``.

        Args:
            assistant_id: ID of the assistant to chat with
            request: Chat request details
            headers: Optional additional HTTP headers (e.g., X-* for MCP propagation)
            timeout: Seconds to wait for the server, as for ``requests``; None waits forever

        Returns:
            The stream of events
        """
        body = request.model_copy(update={"stream": True, "stream_format": "sse"})
        if inspect.isclass(body.output_schema) and issubclass(
            body.output_schema, BaseModel
        ):
            body.output_schema = body.output_schema.model_json_schema()
        return open_sse_stream(
            self._api,
            "POST",
            f"/v1/assistants/{assistant_id}/model",
            json_data=body.model_dump(exclude_none=True, by_alias=True),
            extra_headers=sse_headers(extra=headers),
            timeout=timeout,
        )

    def chat_with_version(
        self,
        assistant_id: str,
        version_number: int,
        request: AssistantChatRequest,
    ) -> Union[requests.Response, BaseModelResponse]:
        """Send a chat request to a specific assistant version.

        Uses the stable chat endpoint with an explicit `version` parameter to
        ensure compatibility with environments that don't expose
        /versions/{version}/model.

        Args:
            assistant_id: ID of the assistant to chat with
            version_number: version to pin chat to
            request: Chat request details

        Returns:
            Chat response or streaming response
        """
        pydantic_schema = None
        if (
            request.output_schema is not None
            and inspect.isclass(request.output_schema)
            and issubclass(request.output_schema, BaseModel)
        ):
            pydantic_schema = deepcopy(request.output_schema)
            request.output_schema = request.output_schema.model_json_schema()

        payload = request.model_dump(exclude_none=True, by_alias=True)
        payload["version"] = version_number

        response = self._api.post(
            f"/v1/assistants/{assistant_id}/model",
            BaseModelResponse,
            json_data=payload,
            stream=request.stream,
        )
        if not request.stream and pydantic_schema:
            response.generated = pydantic_schema.model_validate(response.generated)

        return response

    def chat_by_slug(
        self,
        assistant_slug: str,
        request: AssistantChatRequest,
        headers: dict[str, str] | None = None,
    ) -> Union[requests.Response, BaseModelResponse]:
        """Send a chat request to an assistant by slug.

        Args:
            assistant_slug: Slug of the assistant to chat with
            request: Chat request details
            headers: Optional additional HTTP headers (e.g., X-* for MCP propagation)

        Returns:
            Chat response or streaming response
        """
        pydantic_schema = None
        if (
            request.output_schema is not None
            and inspect.isclass(request.output_schema)
            and issubclass(request.output_schema, BaseModel)
        ):
            pydantic_schema = deepcopy(request.output_schema)
            request.output_schema = request.output_schema.model_json_schema()

        response = self._api.post(
            f"/v1/assistants/slug/{assistant_slug}/model",
            BaseModelResponse,
            json_data=request.model_dump(exclude_none=True, by_alias=True),
            stream=request.stream,
            extra_headers=headers,
        )
        if not request.stream and pydantic_schema:
            response.generated = pydantic_schema.model_validate(response.generated)

        return response

    def ask_virtual(
        self,
        request: VirtualAssistantChatRequest,
        headers: Optional[Dict[str, str]] = None,
    ) -> Union[requests.Response, BaseModelResponse]:
        """Run inference using an inline (virtual) assistant definition.

        No database assistant record is required. History is never persisted.

        Args:
            request: Virtual assistant chat request with inline assistant definition
            headers: Optional additional HTTP headers (e.g., X-* for MCP propagation)

        Returns:
            Chat response or streaming response
        """
        pydantic_schema = None
        if (
            request.output_schema is not None
            and inspect.isclass(request.output_schema)
            and issubclass(request.output_schema, BaseModel)
        ):
            pydantic_schema = deepcopy(request.output_schema)
            request.output_schema = request.output_schema.model_json_schema()

        response = self._api.post(
            "/v1/assistants/virtual/model",
            BaseModelResponse,
            json_data=request.model_dump(exclude_none=True, by_alias=True),
            stream=request.stream,
            extra_headers=headers,
        )
        if not request.stream and pydantic_schema:
            response.generated = pydantic_schema.model_validate(response.generated)

        return response

    def upload_file_to_chat(self, file_path: Path):
        """Upload a file to assistant chat and return the response containing file_url."""

        with open(file_path, "rb") as file:
            files = [
                (
                    "file",
                    (
                        file_path.name,
                        file,
                        mimetypes.guess_type(file_path.name)[0]
                        or "application/octet-stream",
                    ),
                ),
            ]
            response = self._api.post_multipart("/v1/files/", dict, files=files)

        return response

    def export(self, assistant_id: str, request: ExportAssistantPayload):
        """Export an assistant.

        Args:
            assistant_id: ID of the assistant to export
            request: Export request details

        Returns:
             input stream of the exported assistant file"""

        return self._api.post(
            f"/v1/assistants/id/{assistant_id}/export",
            response_model=Any,
            stream=True,
            json_data=request.model_dump(exclude_none=True),
        )

    def evaluate(self, assistant_id: str, request: AssistantEvaluationRequest) -> dict:
        """Evaluate an assistant with a dataset.

        Args:
            assistant_id: ID of the assistant to evaluate
            request: Evaluation request details

        Returns:
            Evaluation results
        """
        return self._api.post(
            f"/v1/assistants/{assistant_id}/evaluate",
            dict,
            json_data=request.model_dump(exclude_none=True),
        )

    def publish(
        self,
        assistant_id: str,
        categories: list[str] | None = None,
        ignore_recommendations: bool = False,
        force_publish: bool = False,
        override_notice: str | None = None,
        sub_assistants_settings: list[SubAssistantPublishSettings] | None = None,
    ) -> dict:
        """Publish an assistant to the marketplace.
        Args:
            assistant_id: ID of the assistant to publish
            categories: List of categories for marketplace classification (e.g., ['quality-assurance'])
            ignore_recommendations: If True, bypass validation and publish anyway
            force_publish: Admins and maintainers only: publish over CRITICAL gate findings.
                Requires override_notice.
            override_notice: Justification for force_publish, 20 to 2000 characters
            sub_assistants_settings: Per-sub-assistant settings (marketplace visibility,
                toolkits, mcp_servers, categories) applied when this assistant has
                sub-assistants
        """
        body = {}
        if categories:
            body["categories"] = categories
        if ignore_recommendations:
            body["ignore_recommendations"] = ignore_recommendations
        if force_publish:
            body["force_publish"] = force_publish
        if override_notice is not None:
            body["override_notice"] = override_notice
        if sub_assistants_settings is not None:
            body["sub_assistants_settings"] = [
                settings.model_dump(exclude_none=True)
                for settings in sub_assistants_settings
            ]

        return self._api.post(
            f"/v1/assistants/{assistant_id}/marketplace/publish",
            dict,
            json_data=body if body else None,
        )

    def unpublish(self, assistant_id: str) -> dict:
        """Unpublish an assistant from the marketplace.
        Args:
            assistant_id: ID of the assistant to publish
        """
        return self._api.post(
            f"/v1/assistants/{assistant_id}/marketplace/unpublish", dict
        )

    def marketplace_validate(self, assistant_id: str) -> dict:
        """Validate an assistant before publishing to the marketplace.
        Args:
            assistant_id: ID of the assistant to validate
        """
        return self._api.post(
            f"/v1/assistants/{assistant_id}/marketplace/publish/validate", dict
        )

    def generate(
        self,
        text: str,
        include_tools: bool = True,
        llm_model: str | None = None,
    ) -> dict:
        """Generate assistant details (name, description, system prompt, ...) from a text with AI.

        Nothing is created: the result is a draft to review.

        Args:
            text: Description of the desired assistant
            include_tools: Whether to suggest toolkits
            llm_model: LLM model to use; platform default when omitted

        Returns:
            Dict with the generated assistant details
        """
        return self._api.post(
            "/v1/assistants/generate",
            dict,
            json_data=without_none(
                {"text": text, "include_tools": include_tools, "llm_model": llm_model}
            ),
            wrap_response=False,
        )

    def generate_prompt(
        self,
        text: str | None = None,
        system_prompt: str | None = None,
        llm_model: str | None = None,
    ) -> dict:
        """Generate or improve an assistant system prompt with AI.

        Args:
            text: Description of what the assistant should do
            system_prompt: Existing system prompt to improve
            llm_model: LLM model to use; platform default when omitted

        Returns:
            Dict with the generated `system_prompt`
        """
        return self._api.post(
            "/v1/assistants/prompt/generate",
            dict,
            json_data=without_none(
                {
                    "text": text,
                    "system_prompt": system_prompt,
                    "llm_model": llm_model,
                }
            ),
            wrap_response=False,
        )

    def refine(
        self,
        name: str | None = None,
        description: str | None = None,
        conversation_starters: list[str] | None = None,
        system_prompt: str | None = None,
        toolkits: list[dict] | None = None,
        context: list[dict] | None = None,
        categories: list[str] | None = None,
        refine_prompt: str | None = None,
        llm_model: str | None = None,
        include_tools: bool = True,
        include_context: bool = True,
        include_categories: bool = True,
        project: str | None = None,
    ) -> dict:
        """Ask AI for recommendations to improve an assistant draft.

        Args:
            name: Draft assistant name
            description: Draft assistant description
            conversation_starters: Draft conversation starters
            system_prompt: Draft system prompt
            toolkits: Selected toolkits
            context: Selected contexts, each with `name` and `context_type`
            categories: Selected categories
            refine_prompt: Custom refinement instructions
            llm_model: LLM model to use; platform default when omitted
            include_tools: Whether to assess toolkits
            include_context: Whether to assess contexts
            include_categories: Whether to assess categories
            project: Project the draft belongs to

        Returns:
            Dict with the recommendations
        """
        return self._api.post(
            "/v1/assistants/refine",
            dict,
            json_data=without_none(
                {
                    "name": name,
                    "description": description,
                    "conversation_starters": conversation_starters,
                    "system_prompt": system_prompt,
                    "toolkits": toolkits,
                    "context": context,
                    "categories": categories,
                    "refine_prompt": refine_prompt,
                    "llm_model": llm_model,
                    "include_tools": include_tools,
                    "include_context": include_context,
                    "include_categories": include_categories,
                    "project": project,
                }
            ),
            wrap_response=False,
        )

    def resume_tool_call(
        self,
        assistant_id: str,
        request: ToolCallResumeRequest,
    ):
        """Resume a paused tool-call after user approval or denial.

        Calls POST /v1/assistants/{id}/model/tool-call/resume.
        When stream=True, returns the raw streaming requests.Response so the
        caller can iterate the NDJSON chunks.  When stream=False, returns a
        parsed dict containing the final generated text.

        Args:
            assistant_id: ID of the assistant that has a pending tool call
            request: Resume request with conversation_id, action, and stream flag

        Returns:
            requests.Response (streaming) or dict (non-streaming)
        """
        import requests as _requests

        response = self._api.post(
            f"/v1/assistants/{assistant_id}/model/tool-call/resume",
            _requests.Response,
            json_data=request.model_dump(),
            stream=request.stream,
        )
        return response

    def react(self, assistant_id: str, request: ReactionRequest) -> dict:
        """React to an assistant with like or dislike.

        If the user already has the opposite reaction, it will be removed.

        Args:
            assistant_id: ID of the assistant to react to
            request: Reaction request containing reaction type ('like' or 'dislike')

        Returns:
            Response from the API
        """
        return self._api.post(
            f"/v1/assistants/{assistant_id}/reactions",
            dict,
            json_data=request.model_dump(exclude_none=True),
        )

    def remove_reactions(self, assistant_id: str) -> dict:
        """Remove all reactions (likes/dislikes) from an assistant for the current user.

        Args:
            assistant_id: ID of the assistant to remove reactions from

        Returns:
            Response from the API
        """
        return self._api.delete(f"/v1/assistants/{assistant_id}/reactions", dict)

    def list_project_mapping(
        self,
        project_name: str,
        feature: AssistantProjectFeature = AssistantProjectFeature.TEAMS,
        page: int = 0,
        per_page: int = 12,
    ) -> AssistantProjectMappingListResponse:
        """List assistants enabled for a project feature (e.g. Teams bot).

        Accessible to any member of ``project_name``, not just project admins.

        Args:
            project_name: Project (application) name to list mappings for
            feature: Feature discriminator, currently only "teams"
            page: Page number, 0-indexed
            per_page: Items per page (default 12, max 10000)

        Returns:
            Paginated list of assistants enabled for the project feature
        """
        feature_value = (
            feature.value if isinstance(feature, AssistantProjectFeature) else feature
        )
        params = PaginationParams(page=page, per_page=per_page).to_dict()
        params["feature"] = feature_value
        params["project"] = project_name
        return self._api.get(
            "/v1/assistants/projects/mapping",
            AssistantProjectMappingListResponse,
            params=params,
            wrap_response=False,
        )

    def enable_for_project(
        self,
        assistant_id: str,
        project_name: str,
        feature: AssistantProjectFeature = AssistantProjectFeature.TEAMS,
    ) -> BaseResponse:
        """Enable an assistant for a project feature (e.g. Teams bot).

        Idempotent — calling this when the mapping already exists returns 200
        with no error. Requires the caller to be a project admin/maintainer
        (or application admin) for ``project_name``.

        Args:
            assistant_id: ID of the assistant to enable
            project_name: Project (application) name to enable the mapping for
            feature: Feature discriminator, currently only "teams"

        Returns:
            Response confirming the assistant was enabled
        """
        request = AssistantProjectMappingRequest(
            project_name=project_name, feature=feature
        )
        return self._api.post(
            f"/v1/assistants/{assistant_id}/projects/mapping",
            BaseResponse,
            json_data=request.model_dump(exclude_none=True),
        )

    def disable_for_project(
        self,
        assistant_id: str,
        project_name: str,
        feature: AssistantProjectFeature = AssistantProjectFeature.TEAMS,
    ) -> BaseResponse:
        """Disable an assistant for a project feature (e.g. Teams bot).

        Raises an HTTP error (404) if the mapping does not exist. Requires the
        caller to be a project admin/maintainer (or application admin) for
        ``project_name``.

        Args:
            assistant_id: ID of the assistant to disable
            project_name: Project (application) name to disable the mapping for
            feature: Feature discriminator, currently only "teams"

        Returns:
            Response confirming the assistant was disabled
        """
        feature_value = (
            feature.value if isinstance(feature, AssistantProjectFeature) else feature
        )
        params = {"project": project_name, "feature": feature_value}
        return self._api.delete(
            f"/v1/assistants/{assistant_id}/projects/mapping",
            BaseResponse,
            params=params,
        )

    def get_user_mapping(
        self,
        assistant_id: str,
        workflow_id: Optional[str] = None,
    ) -> dict:
        """Get the effective personal integration mapping for an assistant.

        Returns the merged per-slot view following the resolution order:
        workflow-scoped → assistant-scoped → auto-lookup → none.

        Args:
            assistant_id: ID of the assistant
            workflow_id: Optional workflow scope. When provided, returns the effective
                selection for that workflow; when omitted, returns assistant-scoped only.

        Returns:
            Mapping response dict with ``tools_config`` list and
            ``has_assistant_scope_selection`` boolean.
        """
        params: dict = {}
        if workflow_id is not None:
            params["workflow_id"] = workflow_id
        return self._api.get(
            f"/v1/assistants/{assistant_id}/users/mapping",
            dict,
            params=params or None,
        )

    def save_user_mapping(
        self,
        assistant_id: str,
        tools_config: list,
        workflow_id: Optional[str] = None,
        apply_to_assistant_scope: bool = False,
    ) -> dict:
        """Save personal integration mapping for an assistant.

        When ``workflow_id`` is supplied and ``apply_to_assistant_scope`` is False,
        a workflow-scoped record is created/updated (the new default on workflow screens).
        When ``apply_to_assistant_scope`` is True, the mapping is promoted to assistant
        scope and any existing workflow-scoped override is removed atomically.

        Args:
            assistant_id: ID of the assistant
            tools_config: List of slot configuration dicts (each with ``slot_id``
                and optionally ``integration_id``)
            workflow_id: Optional workflow scope reference
            apply_to_assistant_scope: When True, saves at assistant scope

        Returns:
            Saved mapping response dict
        """
        payload: dict = {"tools_config": tools_config}
        if workflow_id is not None:
            payload["workflow_id"] = workflow_id
        if apply_to_assistant_scope:
            payload["apply_to_assistant_scope"] = True
        return self._api.post(
            f"/v1/assistants/{assistant_id}/users/mapping",
            dict,
            json_data=payload,
        )

    def delete_user_mapping(
        self,
        assistant_id: str,
        workflow_id: Optional[str] = None,
    ) -> dict:
        """Delete personal integration mapping for an assistant.

        Args:
            assistant_id: ID of the assistant
            workflow_id: When provided, deletes the workflow-scoped record only.
                When omitted, deletes the assistant-scoped record.

        Returns:
            Response from the API
        """
        params: dict = {}
        if workflow_id is not None:
            params["workflow_id"] = workflow_id
        return self._api.delete(
            f"/v1/assistants/{assistant_id}/users/mapping",
            dict,
            params=params or None,
        )

    def list_shared_with(self, assistant_id: str):
        """List users explicitly granted per-user access to the assistant (owner only).

        Calls GET /v1/assistants/{assistant_id}/shared-with.

        Args:
            assistant_id: ID of the assistant

        Returns:
            SharedWithResponse with the current shared_with list
        """
        from ..models.assistant import SharedWithResponse

        return self._api.get(
            f"/v1/assistants/{assistant_id}/shared-with", SharedWithResponse
        )

    def share(self, assistant_id: str, user_ids: list[str]):
        """Grant per-user READ access to the assistant to one or more internal users (owner only).

        Calls POST /v1/assistants/{assistant_id}/share.

        Args:
            assistant_id: ID of the assistant
            user_ids: Internal user ids to grant access to

        Returns:
            SharedWithResponse with the refreshed shared_with list
        """
        from ..models.assistant import ShareUsersRequest, SharedWithResponse

        request = ShareUsersRequest(user_ids=user_ids)
        return self._api.post(
            f"/v1/assistants/{assistant_id}/share",
            SharedWithResponse,
            json_data=request.model_dump(),
        )

    def revoke_share(self, assistant_id: str, user_ids: list[str]):
        """Revoke per-user READ access to the assistant for one or more users (owner only).

        Calls DELETE /v1/assistants/{assistant_id}/share.

        Args:
            assistant_id: ID of the assistant
            user_ids: Internal user ids to revoke access from

        Returns:
            SharedWithResponse with the refreshed shared_with list
        """
        from ..models.assistant import ShareUsersRequest, SharedWithResponse

        request = ShareUsersRequest(user_ids=user_ids)
        return self._api.delete(
            f"/v1/assistants/{assistant_id}/share",
            SharedWithResponse,
            json_data=request.model_dump(),
        )

    def search_sharable_users(self, assistant_id: str, q: str):
        """Search internal users that can be granted access to the assistant (owner only).

        Calls GET /v1/assistants/{assistant_id}/sharable-users?q=<q>. The backend
        requires ``q`` to be at least 2 characters (422 otherwise).

        Args:
            assistant_id: ID of the assistant
            q: Search query matched against name, username and email

        Returns:
            SharableUsersResponse listing matching internal users
        """
        from ..models.assistant import SharableUsersResponse

        return self._api.get(
            f"/v1/assistants/{assistant_id}/sharable-users",
            SharableUsersResponse,
            params={"q": q},
        )
