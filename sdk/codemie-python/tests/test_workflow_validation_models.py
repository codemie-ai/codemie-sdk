"""Tests for the typed workflow save/validation result models."""

import json
import pickle

from codemie_sdk.models.workflow_validation import (
    OUTCOME_ERROR,
    OUTCOME_UNVERIFIED,
    OUTCOME_WARNING,
    ContractCoverage,
    ContractIssue,
    ContractValidationError,
    WorkflowDryRunResult,
    WorkflowSaveResult,
)


def test_old_shape_body_parses_with_empty_warnings_and_no_coverage():
    result = WorkflowSaveResult.from_response({"message": "ok", "data": {"id": "w1"}})
    assert result.message == "ok"
    assert result.warnings == []
    assert result.coverage is None
    assert result.warnings_truncated == 0


def test_unknown_outcome_parses_as_raw_string():
    issue = ContractIssue.model_validate({"id": "x", "outcome": "brand_new"})
    assert issue.outcome == "brand_new"


def test_warning_and_unverified_are_distinguishable():
    warn = ContractIssue.model_validate({"outcome": OUTCOME_WARNING})
    unv = ContractIssue.model_validate({"outcome": OUTCOME_UNVERIFIED})
    assert warn.outcome != unv.outcome
    assert {OUTCOME_ERROR, OUTCOME_WARNING, OUTCOME_UNVERIFIED} == {
        "ERROR",
        "WARNING",
        "UNVERIFIED",
    }


def test_full_body_parses_nested_models():
    result = WorkflowSaveResult.from_response(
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
            "warnings_truncated": 2,
        }
    )
    assert result.warnings[0].meta.strict_source == "s"
    assert isinstance(result.coverage, ContractCoverage)
    assert result.coverage.uncovered_state_ids == []
    assert result.warnings_truncated == 2


def test_dict_like_access_over_data():
    result = WorkflowSaveResult.from_response(
        {"message": "ok", "data": {"id": "w1", "name": "n"}}
    )
    assert result["id"] == "w1"
    assert result.get("name") == "n"
    assert result.get("missing", 5) == 5
    assert "id" in result
    assert set(result.keys()) == {"id", "name"}
    assert result.data == {"id": "w1", "name": "n"}


def test_save_result_is_a_real_dict_with_attributes():
    result = WorkflowSaveResult.from_response(
        {
            "message": "ok",
            "data": {"id": "w1"},
            "warnings": [{"id": "i1"}],
            "coverage": {"validated_states": 1, "total_states": 1},
            "warnings_truncated": 3,
        }
    )
    assert isinstance(result, dict)
    assert result == {"id": "w1"}
    assert json.loads(json.dumps(result)) == {"id": "w1"}
    assert result.copy() == {"id": "w1"}
    assert (result | {"x": 1}) == {"id": "w1", "x": 1}
    assert result.setdefault("y", 2) == 2
    result.update({"z": 3})
    assert result.data == {"id": "w1", "y": 2, "z": 3}
    assert result.id == "w1"
    assert result.message == "ok"
    assert result.warnings[0].id == "i1"
    assert result.coverage.total_states == 1
    assert result.warnings_truncated == 3


def test_dry_run_result_is_truthy_and_carries_warnings():
    result = WorkflowDryRunResult.model_validate(
        {"message": "valid", "warnings": [{"id": "w1"}], "warnings_truncated": 1}
    )
    assert result
    assert result.warnings[0].id == "w1"
    assert result.warnings_truncated == 1


def test_integration_warning_fields_are_kept():
    slot = ContractIssue.model_validate(
        {
            "kind": "consumer_slot",
            "assistant_ref": "a1",
            "tool_name": "t",
            "credential_type": "Jira",
        }
    )
    assert (slot.assistant_ref, slot.tool_name, slot.credential_type) == (
        "a1",
        "t",
        "Jira",
    )
    owner = ContractIssue.model_validate(
        {
            "kind": "tool_access_owner_integration",
            "message": "m",
            "step_id": "s1",
            "tool_name": "t",
            "integration_alias": "alias",
        }
    )
    assert (owner.message, owner.step_id, owner.integration_alias) == (
        "m",
        "s1",
        "alias",
    )


def test_contract_validation_error_pickle_round_trip():
    err = ContractValidationError(
        "rejected",
        errors=[ContractIssue(id="e1", message="bad", state_id="s")],
        warnings=[ContractIssue(id="w1", kind="consumer_slot", tool_name="t")],
        coverage=ContractCoverage(validated_states=1, total_states=2),
        warnings_truncated=4,
    )
    back = pickle.loads(pickle.dumps(err))
    assert type(back) is ContractValidationError
    assert str(back) == "rejected"
    assert back.errors[0].id == "e1"
    assert back.errors[0].state_id == "s"
    assert back.warnings[0].tool_name == "t"
    assert back.coverage.total_states == 2
    assert back.warnings_truncated == 4


def test_unwrapped_body_keeps_workflow_keys_minus_meta():
    result = WorkflowSaveResult.from_response(
        {
            "id": "w1",
            "name": "n",
            "message": "ok",
            "warnings": [],
            "coverage": None,
            "warnings_truncated": 0,
        }
    )
    assert dict(result) == {"id": "w1", "name": "n"}
    assert result.message == "ok"


def test_malformed_issue_does_not_raise_after_a_successful_save():
    result = WorkflowSaveResult.from_response(
        {
            "message": "ok",
            "data": {"id": "w1"},
            "warnings": [{"id": 5, "message": "bad id"}, {"id": "w", "message": "m"}],
            "coverage": {"validated_states": "many"},
        }
    )
    assert result["id"] == "w1"
    assert [w.id for w in result.warnings] == ["w"]
    assert result.coverage is None


def test_dry_run_result_accepts_null_fields():
    result = WorkflowDryRunResult.model_validate(
        {"warnings": None, "warnings_truncated": None}
    )
    assert result.warnings == []
    assert result.warnings_truncated == 0


def test_contract_validation_error_lives_in_exceptions_module():
    from codemie_sdk import exceptions

    assert exceptions.ContractValidationError is ContractValidationError
