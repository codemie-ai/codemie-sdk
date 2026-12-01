"""Typed results for workflow save calls and contract validation."""

import logging
from typing import Any, Dict, List, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)

from codemie_sdk.exceptions import (  # noqa: F401  (re-exported for compatibility)
    ContractValidationError,
    _rebuild_contract_validation_error,
)

logger = logging.getLogger(__name__)

# Keys of a save response that are not part of the saved workflow.
_SAVE_META_KEYS = ("message", "warnings", "coverage", "warnings_truncated")

OUTCOME_ERROR = "ERROR"
OUTCOME_WARNING = "WARNING"
OUTCOME_UNVERIFIED = "UNVERIFIED"

# Known values of other open-string vocabularies; unknown values still parse.
KIND_CONTRACT_VALIDATION = "contract_validation"
STRICT_SOURCE_WORKFLOW = "workflow"
STRICT_SOURCE_STATE = "state"
MODE_WARN = "warn"
MODE_STRICT = "strict"


class ContractIssueMeta(BaseModel):
    """Display metadata for a contract issue."""

    model_config = ConfigDict(extra="ignore")

    label: Optional[str] = None
    strict_source: Optional[str] = None


class ContractIssue(BaseModel):
    """One contract validation finding. ``outcome`` is an open string."""

    model_config = ConfigDict(extra="ignore")

    id: Optional[str] = None
    message: Optional[str] = None
    path: Optional[str] = None
    details: Optional[Any] = None
    state_id: Optional[str] = None
    config_line: Optional[int] = None
    config_path: Optional[str] = None
    config_section: Optional[str] = None
    outcome: Optional[str] = None
    meta: Optional[ContractIssueMeta] = None
    kind: Optional[str] = None
    # Fields of integration warnings (``consumer_slot``,
    # ``tool_access_owner_integration``); absent on contract findings.
    assistant_ref: Optional[str] = None
    tool_name: Optional[str] = None
    credential_type: Optional[str] = None
    step_id: Optional[str] = None
    integration_alias: Optional[str] = None


class ContractCoverage(BaseModel):
    """How much of the workflow the contract validation covered."""

    model_config = ConfigDict(extra="ignore")

    validated_states: int = 0
    total_states: int = 0
    uncovered_state_ids: List[str] = Field(default_factory=list)
    analysed: Optional[bool] = None
    cap_reached: Optional[bool] = None


def _as_count(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _parse_issues(raw: Any) -> List[ContractIssue]:
    """Parse issues leniently: an entry that does not validate is logged and dropped."""
    issues: List[ContractIssue] = []
    if raw is None:
        return issues
    if not isinstance(raw, list):
        logger.warning("Ignoring contract warnings that are not a list")
        return issues
    for item in raw:
        try:
            issues.append(ContractIssue.model_validate(item))
        except ValidationError:
            logger.warning("Dropping a contract issue that failed to parse")
    return issues


def _parse_coverage(raw: Any) -> Optional[ContractCoverage]:
    if raw is None:
        return None
    try:
        return ContractCoverage.model_validate(raw)
    except ValidationError:
        logger.warning("Dropping contract coverage that failed to parse")
        return None


class WorkflowSaveResult(dict):
    """Result of creating or updating a workflow.

    A ``dict`` whose items are the keys of the saved workflow (the ``data``
    object of the response), exactly as ``create_workflow`` and ``update``
    returned before, so ``json.dumps``, ``isinstance(result, dict)``, ``==``,
    ``copy``, ``|``, ``setdefault`` and ``update`` keep working. The rest of
    the response is on attributes: ``message``, ``warnings``, ``coverage`` and
    ``warnings_truncated`` (number of warnings the backend omitted; 0 when
    none). ``result.data`` returns the saved workflow as a plain dict. Reading
    ``result.id`` falls back to the item of that name.
    """

    message: Optional[str]
    warnings: List[ContractIssue]
    coverage: Optional[ContractCoverage]
    warnings_truncated: int

    def __init__(
        self,
        data: Optional[Dict[str, Any]] = None,
        *,
        message: Optional[str] = None,
        warnings: Optional[List[ContractIssue]] = None,
        coverage: Optional[ContractCoverage] = None,
        warnings_truncated: int = 0,
    ):
        super().__init__(data or {})
        self.message = message
        self.warnings = warnings if warnings is not None else []
        self.coverage = coverage
        self.warnings_truncated = warnings_truncated

    @classmethod
    def from_response(cls, body: Any) -> "WorkflowSaveResult":
        """Build the result from the whole response body.

        The saved workflow is ``body["data"]`` when that is a dict; otherwise
        the body minus its meta keys, so an unwrapped response still works.
        Issues or coverage that fail to parse are logged and dropped: the
        workflow is already saved, so the call must not raise.
        """
        body = body if isinstance(body, dict) else {}
        data = body.get("data")
        if not isinstance(data, dict):
            data = {k: v for k, v in body.items() if k not in _SAVE_META_KEYS}
        return cls(
            data,
            message=body.get("message"),
            warnings=_parse_issues(body.get("warnings")),
            coverage=_parse_coverage(body.get("coverage")),
            warnings_truncated=_as_count(body.get("warnings_truncated")),
        )

    @property
    def data(self) -> Dict[str, Any]:
        """The saved workflow as a plain dict."""
        return dict(self)

    def __getattr__(self, name: str) -> Any:
        if not name.startswith("_") and name in self:
            return self[name]
        raise AttributeError(name)


class WorkflowDryRunResult(BaseModel):
    """Result of a successful dry-run. Nothing is saved, so there is no ``data``."""

    model_config = ConfigDict(extra="ignore")

    message: Optional[str] = None
    warnings: List[ContractIssue] = Field(default_factory=list)
    coverage: Optional[ContractCoverage] = None
    warnings_truncated: int = 0
    """Number of warnings omitted by the backend cap; 0 when none."""

    @field_validator("warnings", mode="before")
    @classmethod
    def _null_warnings(cls, value: Any) -> Any:
        return [] if value is None else value

    @field_validator("warnings_truncated", mode="before")
    @classmethod
    def _null_warnings_truncated(cls, value: Any) -> Any:
        return 0 if value is None else value


class WorkflowFinding(BaseModel):
    """One runtime finding recorded for a workflow execution.

    ``check`` and ``mode`` are open strings. Depends on an unmerged backend
    branch; until it ships, executions carry no findings.
    """

    model_config = ConfigDict(extra="ignore")

    id: Optional[str] = None
    execution_state_id: Optional[str] = None
    state_id: Optional[str] = None
    iteration_key: Optional[str] = None
    check: Optional[str] = None
    field: Optional[str] = None
    expected: Optional[Any] = None
    actual: Optional[Any] = None
    mode: Optional[str] = None
    message: Optional[str] = None
    provenance: Optional[Dict[str, Any]] = None
    date: Optional[str] = None
