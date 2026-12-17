"""Workflow models."""

from datetime import datetime
from enum import StrEnum, Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from codemie_sdk.models.common import ListPagination, User, TokensUsage
from codemie_sdk.models.headroom import HeadroomOverride
from codemie_sdk.models.workflow_validation import WorkflowFinding


class WorkflowMode(StrEnum):
    """Available workflow modes."""

    SEQUENTIAL = "Sequential"
    AUTONOMOUS = "Autonomous"


class WorkflowCreateRequest(BaseModel):
    """Request model for workflow creation."""

    model_config = ConfigDict(populate_by_name=True)

    project: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: str | None = None
    start_hint: str | None = None
    yaml_config: str = Field(..., min_length=1)
    mode: WorkflowMode = WorkflowMode.SEQUENTIAL
    shared: bool = False
    icon_url: str | None = None
    categories: list[str] = Field(default_factory=list)
    conversation_starters: list[str] | None = None


class WorkflowUpdateRequest(BaseModel):
    """Request model for workflow updates."""

    model_config = ConfigDict(populate_by_name=True)
    project: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    start_hint: str | None = None
    yaml_config: str = Field(..., min_length=1)
    mode: WorkflowMode | None = None
    shared: bool | None = None
    icon_url: str | None = None
    categories: list[str] | None = None
    conversation_starters: list[str] | None = None


class Workflow(BaseModel):
    """Workflow template model."""

    def __getitem__(self, key):
        return getattr(self, key)

    model_config = ConfigDict(populate_by_name=True)

    id: str | None = None
    project: str
    name: str
    description: str | None = None
    start_hint: str | None = None
    yaml_config: str | None = None
    mode: WorkflowMode = WorkflowMode.SEQUENTIAL
    shared: bool = False
    icon_url: str | None = None
    categories: list[str] = Field(default_factory=list)
    conversation_starters: list[str] = Field(default_factory=list)
    created_date: datetime | None = Field(None, alias="date")
    update_date: datetime | None = Field(None)
    created_by: User | None = None
    display_name: str | None = None
    required_variables: list[str] = Field(default_factory=list)
    headroom_config: HeadroomOverride | None = None
    unique_users_count: int | None = Field(
        default=None,
        description="Number of unique users who have run this workflow",
    )


class WorkflowRevision(BaseModel):
    """A saved revision of a workflow's YAML configuration."""

    model_config = ConfigDict(extra="ignore")

    revision_index: int = Field(
        ..., description="Absolute 0-based position in the full history, newest first"
    )
    yaml_config: str
    date: datetime
    created_by: User | None = None
    change_notes: str | None = None


class WorkflowVersionHistoryResponse(BaseModel):
    """One page of a workflow's revision history."""

    model_config = ConfigDict(extra="ignore")

    revisions: list[WorkflowRevision] = Field(default_factory=list)
    total_revisions: int
    workflow_name: str
    workflow_id: str


class WorkflowRollbackRequest(BaseModel):
    """Request model for rolling a workflow back to an earlier revision."""

    revision_index: int = Field(..., ge=0)
    change_notes: str | None = Field(default=None, max_length=1000)


class DisabledMcpServerInfo(BaseModel):
    """One mcp_servers link a rollback disabled because its catalog entry is
    unavailable. The backend reports these fields in snake_case already."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    mcp_config_id: str | None = None
    reason: str | None = None
    address: str | None = None


class WorkflowRollbackResponse(BaseModel):
    """Response for a workflow rollback.

    The backend wraps this in a model with ``alias_generator=to_camel``, so the
    raw JSON carries ``disabledMcpServers`` even though the nested
    ``DisabledMcpServerInfo`` fields stay snake_case. ``populate_by_name`` plus the
    alias below let ``model_validate`` read the camelCase wire field while
    ``model_dump()`` (no ``by_alias``) still writes it back out as
    ``disabled_mcp_servers``, consistent with the rest of the SDK's conventions.
    """

    model_config = ConfigDict(populate_by_name=True)

    message: str
    disabled_mcp_servers: list[DisabledMcpServerInfo] = Field(
        default_factory=list, alias="disabledMcpServers"
    )


class ExecutionStatus(str, Enum):
    IN_PROGRESS = "In Progress"
    NOT_STARTED = "Not Started"
    INTERRUPTED = "Interrupted"
    FAILED = "Failed"
    SUCCEEDED = "Succeeded"
    ABORTED = "Aborted"
    RECOVERING = "RECOVERING"
    NEEDS_TRIAGE = "NEEDS_TRIAGE"
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"


class RecoveryView(BaseModel):
    """Recovery details of an execution.

    Filled for ``NEEDS_TRIAGE`` and ``RECOVERING`` executions, on a single get and on
    list items. On list items, fields that come only from the Redis record can be null.
    """

    model_config = ConfigDict(extra="ignore")

    reason: str | None = None
    interrupted_step: str | None = None
    attempt: int | None = None
    last_checkpoint_at: datetime | None = None
    computed_next_attempt_at: datetime | None = None


class WorkflowExecution(BaseModel):
    """Model representing a workflow execution."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    execution_id: str
    workflow_id: str
    status: ExecutionStatus = Field(alias="overall_status")
    created_date: datetime = Field(alias="date")
    prompt: str
    updated_date: datetime | None = Field(alias="update_date")
    created_by: User
    conversation_id: str | None = None
    tokens_usage: TokensUsage | None = None
    attributes: dict[str, str] | None = None
    # Runtime findings. These three fields depend on an unmerged backend
    # branch; older backends omit them and the defaults apply.
    findings: list[WorkflowFinding] = Field(default_factory=list)
    findings_total: int | None = None
    dropped_count: int | None = None
    # Recovery details; null for other statuses and on older backends.
    recovery: RecoveryView | None = None

    @field_validator("findings", mode="before")
    @classmethod
    def _null_findings(cls, value: object) -> object:
        return [] if value is None else value

    def findings_by_state(self) -> dict[str, list[WorkflowFinding]]:
        """Group ``findings`` by ``state_id``; findings without one are skipped."""
        grouped: dict[str, list[WorkflowFinding]] = {}
        for finding in self.findings:
            if finding.state_id is None:
                continue
            grouped.setdefault(finding.state_id, []).append(finding)
        return grouped


class WorkflowEvaluationRequest(BaseModel):
    """Model for workflow evaluation request."""

    model_config = ConfigDict(extra="ignore")

    dataset_id: str = Field(description="ID of the dataset to use for evaluation")
    experiment_name: str = Field(description="Name of the evaluation experiment")
    max_concurrency: int = Field(
        default=1, ge=1, le=5, description="Maximum number of concurrent evaluations"
    )


class WorkflowGeneratorRequest(BaseModel):
    """Request model for generating a workflow from a natural language description.

    Maps to the backend's ``WorkflowGeneratorRequest``
    (``src/codemie/rest_api/models/workflow_generator.py``), where the wire field
    for the natural language description is ``text`` (not ``nl_query`` — that name
    is only used internally as the service-layer parameter).
    """

    text: str = Field(..., min_length=1)
    llm_model: str | None = None
    persist: bool = False
    guardrail_ids: list[str] | None = None


class WorkflowGeneratedState(BaseModel):
    """A single generated state (node) inside a generated workflow config."""

    model_config = ConfigDict(extra="allow")

    id: str | None = None
    assistant_id: str | None = None
    tool_id: str | None = None
    custom_node_id: str | None = None
    task: str | None = None
    next: dict | None = None


class WorkflowGeneratedAssistant(BaseModel):
    """A single generated assistant reference inside a generated workflow config."""

    model_config = ConfigDict(extra="allow")

    id: str | None = None
    assistant_id: str | None = None


class WorkflowGeneratorConfig(BaseModel):
    """The generated workflow configuration returned by the generator.

    Mirrors the backend's ``CreateWorkflowRequest`` shape
    (``src/codemie/core/workflow_models/workflow_models.py``). Uses
    ``extra="allow"`` since the backend model carries additional fields (e.g.
    ``guardrail_assignments``) that are not required for test assertions.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    name: str
    description: str | None = None
    project: str | None = None
    mode: WorkflowMode = WorkflowMode.SEQUENTIAL
    yaml_config: str | None = None
    shared: bool = True
    assistants: list[WorkflowGeneratedAssistant] = Field(default_factory=list)
    tools: list[dict] = Field(default_factory=list)
    states: list[WorkflowGeneratedState] = Field(default_factory=list)
    supervisor_prompt: str | None = ""
    meta_config: str | None = None


class WorkflowGeneratorResponse(BaseModel):
    """Response model for ``POST /v1/workflows/generate``."""

    model_config = ConfigDict(populate_by_name=True)

    workflow_config: WorkflowGeneratorConfig
    workflow_id: str | None = None


class WorkflowListPage(BaseModel):
    """One page of the workflows list with its pagination block."""

    model_config = ConfigDict(extra="ignore")

    data: list[Workflow] = Field(default_factory=list)
    pagination: ListPagination
