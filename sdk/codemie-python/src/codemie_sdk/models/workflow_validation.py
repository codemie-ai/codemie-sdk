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
        """Build the result from the whole response body."""
        body = body if isinstance(body, dict) else {}
        data = body.get("data")
        coverage = body.get("coverage")
        return cls(
            data if isinstance(data, dict) else {},
            message=body.get("message"),
            warnings=[
                ContractIssue.model_validate(w) for w in body.get("warnings") or []
            ],
            coverage=ContractCoverage.model_validate(coverage)
            if coverage is not None
            else None,
            warnings_truncated=int(body.get("warnings_truncated") or 0),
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

    def __reduce__(self) -> Any:
        # The keyword-only arguments defeat the default exception pickling,
        # which calls ``cls(*args)``. The HTTP response is not carried over.
        return (
            _rebuild_contract_validation_error,
            (
                type(self),
                self.args[0] if self.args else "",
                self.errors,
                self.warnings,
                self.coverage,
                self.warnings_truncated,
            ),
        )


def _rebuild_contract_validation_error(
    cls: Any,
    message: str,
    errors: List[ContractIssue],
    warnings: List[ContractIssue],
    coverage: Optional[ContractCoverage],
    warnings_truncated: int,
) -> ContractValidationError:
    return cls(
        message,
        errors=errors,
        warnings=warnings,
        coverage=coverage,
        warnings_truncated=warnings_truncated,
    )
