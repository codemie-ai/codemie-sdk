"""Runtime findings on WorkflowExecution."""

from unittest.mock import MagicMock

from codemie_sdk import WorkflowFinding
from codemie_sdk.models.workflow import WorkflowExecution
from codemie_sdk.services.workflow_execution import WorkflowExecutionService


def _body(**extra):
    body = {
        "id": "e1",
        "execution_id": "x1",
        "workflow_id": "w1",
        "overall_status": "Succeeded",
        "date": "2026-01-01T00:00:00",
        "update_date": None,
        "prompt": "p",
        "created_by": {"user_id": "u", "username": "u", "name": "U"},
    }
    body.update(extra)
    return body


def _finding(fid, state_id, check="schema", mode="warn"):
    return {
        "id": fid,
        "execution_state_id": "es-" + fid,
        "state_id": state_id,
        "iteration_key": None,
        "check": check,
        "field": "a.b",
        "expected": "int",
        "actual": "str",
        "mode": mode,
        "message": "m",
        "provenance": {"source": "runtime", "check_id": "c1"},
        "date": "2026-01-01T00:00:00",
        "unknown_extra": 1,
    }


def test_findings_parse_and_group_by_state():
    ex = WorkflowExecution.model_validate(
        _body(
            findings=[_finding("1", "s1"), _finding("2", "s2"), _finding("3", "s1")],
            findings_total=5,
            dropped_count=2,
        )
    )
    assert [f.id for f in ex.findings] == ["1", "2", "3"]
    assert isinstance(ex.findings[0], WorkflowFinding)
    assert ex.findings[0].check == "schema"
    assert ex.findings_total == 5
    assert ex.dropped_count == 2
    grouped = ex.findings_by_state()
    assert {k: [f.id for f in v] for k, v in grouped.items()} == {
        "s1": ["1", "3"],
        "s2": ["2"],
    }


def test_list_shaped_body_with_only_counts():
    ex = WorkflowExecution.model_validate(_body(findings_total=3, dropped_count=0))
    assert ex.findings == []
    assert ex.findings_total == 3
    assert ex.dropped_count == 0
    assert ex.findings_by_state() == {}


def test_body_without_fields_and_unknown_vocabulary():
    ex = WorkflowExecution.model_validate(_body())
    assert ex.findings == []
    assert ex.findings_total is None
    assert ex.dropped_count is None
    ex = WorkflowExecution.model_validate(
        _body(findings=[_finding("1", "s1", check="brand_new", mode="future")])
    )
    assert ex.findings[0].check == "brand_new"
    assert ex.findings[0].mode == "future"


def test_create_passes_counts_without_findings_key():
    api = MagicMock()
    api.post.return_value = {
        "execution_id": "x1",
        "findings_total": 4,
        "dropped_count": 1,
    }
    result = WorkflowExecutionService(api, "wf-1").create(user_input="hi")
    assert result["findings_total"] == 4
    assert result["dropped_count"] == 1
    assert "findings" not in result


def test_finding_provenance_object_parses():
    ex = WorkflowExecution.model_validate(_body(findings=[_finding("1", "s1")]))
    assert ex.findings[0].provenance == {"source": "runtime", "check_id": "c1"}


def test_null_findings_parse_as_empty_list():
    ex = WorkflowExecution.model_validate(_body(findings=None))
    assert ex.findings == []
    assert ex.findings_by_state() == {}


def test_findings_without_state_id_are_skipped_when_grouping():
    ex = WorkflowExecution.model_validate(
        _body(findings=[_finding("1", None), _finding("2", "s")])
    )
    grouped = ex.findings_by_state()
    assert list(grouped) == ["s"]
    assert [f.id for f in grouped["s"]] == ["2"]
