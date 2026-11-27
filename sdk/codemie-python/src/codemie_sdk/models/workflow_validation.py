"""Typed results for workflow save calls and contract validation."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

OUTCOME_ERROR = "error"
OUTCOME_WARNING = "warning"
OUTCOME_UNVERIFIED = "unverified"


class _DictLike(BaseModel):
    """Read-only mapping access over the ``data`` object of a save result.

    ``create_workflow`` and ``update`` used to return the ``data`` dict
    directly, so existing callers index the result. This keeps them working.
    It is a second access path to ``data`` and is meant to be deprecated
    later; new code should read ``result.data``.
    """

    data: Dict[str, Any] = Field(default_factory=dict)

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def __contains__(self, key: object) -> bool:
        return key in self.data

    def keys(self) -> Any:
        return self.data.keys()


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
    warnings_truncated: bool = False
