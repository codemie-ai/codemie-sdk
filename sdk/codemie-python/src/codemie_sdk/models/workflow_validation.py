"""Typed results for workflow save calls and contract validation."""

from typing import Any, Dict, List, Optional

import requests
from pydantic import BaseModel, ConfigDict, Field

OUTCOME_ERROR = "ERROR"
OUTCOME_WARNING = "WARNING"
OUTCOME_UNVERIFIED = "UNVERIFIED"

# Known values of other open-string vocabularies; unknown values still parse.
KIND_CONTRACT_VALIDATION = "contract_validation"
STRICT_SOURCE_WORKFLOW = "workflow"
STRICT_SOURCE_STATE = "state"
MODE_WARN = "warn"
MODE_STRICT = "strict"


class _DictLike(BaseModel):
    """Read-only mapping access over the ``data`` object of a save result.

    ``create_workflow`` and ``update`` used to return the ``data`` dict
    directly, so existing callers index the result. This keeps them working.
    It is a second access path to ``data`` and is meant to be deprecated
    later; new code should read ``result.data``.
    """

    data: Dict[str, Any] = Field(default_factory=dict)

    def __getattr__(self, name: str) -> Any:
        # Pydantic first (private attributes); fall back to ``data`` keys so
        # ``result.id`` keeps working as it did on the old dict return value.
        try:
            return super().__getattr__(name)  # type: ignore[misc]
        except AttributeError:
            if not name.startswith("_"):
                data = self.__dict__.get("data")
                if isinstance(data, dict) and name in data:
                    return data[name]
            raise

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def __contains__(self, key: object) -> bool:
        return key in self.data

    def keys(self) -> Any:
        return self.data.keys()

    def items(self) -> Any:
        return self.data.items()

    def values(self) -> Any:
        return self.data.values()

    def __iter__(self) -> Any:  # type: ignore[override]
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)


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


class ContractCoverage(BaseModel):
    """How much of the workflow the contract validation covered."""

    model_config = ConfigDict(extra="ignore")

    validated_states: int = 0
    total_states: int = 0
    uncovered_state_ids: List[str] = Field(default_factory=list)
    analysed: Optional[bool] = None
    cap_reached: Optional[bool] = None


class WorkflowSaveResult(_DictLike):
    """Result of creating or updating a workflow."""

    model_config = ConfigDict(extra="ignore")

    message: Optional[str] = None
    warnings: List[ContractIssue] = Field(default_factory=list)
    coverage: Optional[ContractCoverage] = None
    warnings_truncated: int = 0
    """Number of warnings omitted by the backend cap; 0 when none."""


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


class ContractValidationError(requests.HTTPError):
    """A workflow save or dry-run was rejected by contract validation.

    Raised only for an HTTP 400 whose ``error.details.error_type`` is
    ``contract_validation``. The original ``requests.HTTPError`` is the
    ``__cause__``. Issue text comes from the workflow author: escape it
    before rendering it as HTML.
    """

    def __init__(
        self,
        message: str,
        *,
        errors: List[ContractIssue],
        warnings: List[ContractIssue],
        coverage: Optional[ContractCoverage] = None,
        warnings_truncated: int = 0,
        response: Any = None,
    ):
        super().__init__(message, response=response)
        self.errors = errors
        self.warnings = warnings
        self.coverage = coverage
        self.warnings_truncated = warnings_truncated
