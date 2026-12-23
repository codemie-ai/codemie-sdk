"""Workflow execution payload models."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkflowExecutionCreateRequest(BaseModel):
    """Request model for workflow execution creation."""

    model_config = ConfigDict(populate_by_name=True)

    user_input: str | dict | list | int | float | bool = Field(
        None, description="User input for the workflow execution"
    )
    file_name: str | None = Field(
        None, description="File name associated with the workflow execution"
    )
    file_names: list[str] | None = Field(
        None, description="File references provided as inputs to the workflow run"
    )
    conversation_id: str | None = Field(
        None, description="Conversation ID for workflow chat mode"
    )
    session_id: str | None = Field(
        None,
        description="Session identifier for Langfuse tracing. If not provided, execution_id will be used as fallback.",
    )
    propagate_headers: bool = Field(
        default=False,
        description="Enable propagation of X-* HTTP headers to MCP servers during tool execution",
    )
    tags: list[str] | None = Field(
        None, description="Tags to attach to the workflow execution trace in Langfuse"
    )
    attributes: dict[str, str] | None = Field(
        None,
        description="Analytics labels for this execution: string keys and string values",
    )
    disable_cache: bool | None = Field(
        None,
        description="Turn provider prompt caching off for the workflow's agent LLM calls. "
        "If not specified, the server default (false) applies.",
    )
    stream: bool | None = Field(
        None, description="Stream the run's events. Not sent when None."
    )
    stream_format: Literal["sse", "ndjson"] | None = Field(
        None, description="Wire format of a streamed run. Not sent when None."
    )
