"""Tests for the typed workflow save/validation result models."""

from codemie_sdk.models.workflow_validation import (
    OUTCOME_ERROR,
    OUTCOME_UNVERIFIED,
    OUTCOME_WARNING,
    ContractCoverage,
    ContractIssue,
    WorkflowSaveResult,
)


def test_old_shape_body_parses_with_empty_warnings_and_no_coverage():
    result = WorkflowSaveResult.model_validate({"message": "ok", "data": {"id": "w1"}})
    assert result.message == "ok"
    assert result.warnings == []
    assert result.coverage is None
    assert result.warnings_truncated is False


def test_unknown_outcome_parses_as_raw_string():
    issue = ContractIssue.model_validate({"id": "x", "outcome": "brand_new"})
    assert issue.outcome == "brand_new"


def test_warning_and_unverified_are_distinguishable():
    warn = ContractIssue.model_validate({"outcome": OUTCOME_WARNING})
    unv = ContractIssue.model_validate({"outcome": OUTCOME_UNVERIFIED})
    assert warn.outcome != unv.outcome
    assert {OUTCOME_ERROR, OUTCOME_WARNING, OUTCOME_UNVERIFIED} == {
        "error",
        "warning",
        "unverified",
    }


def test_full_body_parses_nested_models():
    result = WorkflowSaveResult.model_validate(
        {
            "message": "ok",
            "data": {},
            "warnings": [
                {
                    "id": "i1",
                    "message": "m",
                    "meta": {"label": "L", "strict_source": "s"},
                    "extra_field": 1,
                }
            ],
            "coverage": {"validated_states": 1, "total_states": 2},
            "warnings_truncated": True,
        }
    )
    assert result.warnings[0].meta.strict_source == "s"
    assert isinstance(result.coverage, ContractCoverage)
    assert result.coverage.uncovered_state_ids == []
    assert result.warnings_truncated is True


def test_dict_like_access_over_data():
    result = WorkflowSaveResult.model_validate(
        {"message": "ok", "data": {"id": "w1", "name": "n"}}
    )
    assert result["id"] == "w1"
    assert result.get("name") == "n"
    assert result.get("missing", 5) == 5
    assert "id" in result
    assert set(result.keys()) == {"id", "name"}
    assert result.data == {"id": "w1", "name": "n"}
