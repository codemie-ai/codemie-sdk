"""Models for direct tool invocation."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ToolInvokeParams(BaseModel):
    """Optional execution parameters of a direct tool invocation."""

    model_config = ConfigDict(extra="ignore")

    retry_count: int | None = None
    output_limit: int | None = None
    output_format: str | None = None


class ToolInvokeRequest(BaseModel):
    """Request body of POST /v1/tools/{tool_name}/invoke."""

    model_config = ConfigDict(extra="ignore")

    project: str = Field(..., description="Project the tool runs in")
    llm_model: str | None = Field(
        None, description="LLM model name; the platform default when omitted"
    )
    tool_args: dict[str, Any] = Field(default_factory=dict)
    tool_attributes: dict[str, Any] = Field(default_factory=dict)
    tool_creds: dict[str, Any] | None = Field(None, repr=False)
    datasource_id: str | None = None
    params: ToolInvokeParams | None = None


class ToolInvokeResponse(BaseModel):
    """Response of POST /v1/tools/{tool_name}/invoke."""

    model_config = ConfigDict(extra="ignore")

    output: str | None = None
    error: str | None = None
    metadata: dict[str, Any] | None = None
