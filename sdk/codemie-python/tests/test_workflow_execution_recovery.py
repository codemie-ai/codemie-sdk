"""Recovery view on WorkflowExecution and resume or abort error handling."""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk import RecoveryView
from codemie_sdk.models.workflow import WorkflowExecution
from codemie_sdk.services.workflow_execution import WorkflowExecutionService
from codemie_sdk.utils import ApiRequestHandler

FULL_RECOVERY = {
    "reason": "pod lost",
    "interrupted_step": "state-a",
    "attempt": 2,
    "last_checkpoint_at": "2026-01-01T10:00:00",
    "computed_next_attempt_at": "2026-01-01T10:05:00",
}
RECOVERY_FIELDS = list(FULL_RECOVERY)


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


def test_recovery_full_object_is_typed():
    ex = WorkflowExecution.model_validate(
        _body(overall_status="RECOVERING", recovery=FULL_RECOVERY)
    )
    assert isinstance(ex.recovery, RecoveryView)
    assert ex.recovery.reason == "pod lost"
    assert ex.recovery.interrupted_step == "state-a"
    assert ex.recovery.attempt == 2
    assert isinstance(ex.recovery.attempt, int)
    assert ex.recovery.last_checkpoint_at == datetime(2026, 1, 1, 10, 0, 0)
    assert ex.recovery.computed_next_attempt_at == datetime(2026, 1, 1, 10, 5, 0)


def test_recovery_null_is_none():
    assert WorkflowExecution.model_validate(_body(recovery=None)).recovery is None


def test_recovery_absent_is_none():
    assert WorkflowExecution.model_validate(_body()).recovery is None


def test_recovery_with_all_fields_null():
    ex = WorkflowExecution.model_validate(
        _body(recovery=dict.fromkeys(RECOVERY_FIELDS))
    )
    assert isinstance(ex.recovery, RecoveryView)
    for name in RECOVERY_FIELDS:
        assert getattr(ex.recovery, name) is None


def test_recovery_unknown_keys_are_ignored():
    ex = WorkflowExecution.model_validate(
        _body(recovery={**FULL_RECOVERY, "future_field": 1})
    )
    assert ex.recovery.attempt == 2


def test_recovery_view_is_exported():
    import codemie_sdk

    assert "RecoveryView" in codemie_sdk.__all__


@pytest.mark.parametrize("status", ["NEEDS_TRIAGE", "RECOVERING"])
def test_get_returns_recovery(status):
    api = MagicMock()
    api.get.return_value = WorkflowExecution.model_validate(
        _body(overall_status=status, recovery=FULL_RECOVERY)
    )
    result = WorkflowExecutionService(api, "wf-1").get("x1")
    assert result.status.value == status
    assert result.recovery.attempt == 2
    assert api.get.call_args.args[0] == "/v1/workflows/wf-1/executions/x1"


def test_list_items_parse_recovery_per_status():
    """List items carry recovery: parsed for NEEDS_TRIAGE, null for SUCCEEDED."""
    partial = {"reason": "pod lost", "attempt": 1}  # Redis-only fields are null
    api = MagicMock()
    api.get.return_value = [
        WorkflowExecution.model_validate(
            _body(id="a", overall_status="NEEDS_TRIAGE", recovery=partial)
        ),
        WorkflowExecution.model_validate(
            _body(id="b", overall_status="Succeeded", recovery=None)
        ),
    ]
    result = WorkflowExecutionService(api, "wf-1").list()
    assert isinstance(result[0].recovery, RecoveryView)
    assert result[0].recovery.reason == "pod lost"
    assert result[0].recovery.attempt == 1
    assert result[0].recovery.interrupted_step is None
    assert result[0].recovery.last_checkpoint_at is None
    assert result[1].recovery is None


def test_list_without_recovery():
    api = MagicMock()
    api.get.return_value = [
        WorkflowExecution.model_validate(_body(id="a")),
        WorkflowExecution.model_validate(_body(id="b")),
    ]
    result = WorkflowExecutionService(api, "wf-1").list()
    assert [e.recovery for e in result] == [None, None]


def _response(status, body):
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status
    resp.content = b"{}"
    resp.json.return_value = body
    if status >= 400:
        resp.raise_for_status.side_effect = requests.HTTPError(
            str(status), response=resp
        )
    return resp


def _service():
    handler = ApiRequestHandler("https://api.example.com", "token")
    return WorkflowExecutionService(handler, "wf-1")


UNAVAILABLE = {
    "error": {
        "message": "workflow recovery is unavailable",
        "help": "Retry the resume later.",
    }
}


@pytest.mark.parametrize(
    "status,body",
    [
        (403, {"error": {"message": "forbidden"}}),
        (409, {"error": {"message": "execution is not resumable"}}),
        (503, UNAVAILABLE),
    ],
)
def test_resume_errors_propagate_as_http_error(status, body):
    with patch("requests.put", return_value=_response(status, body)):
        with pytest.raises(requests.HTTPError) as info:
            _service().resume("x1")
    assert type(info.value) is requests.HTTPError
    assert info.value.response.status_code == status
    assert info.value.response.json() == body


@pytest.mark.parametrize("status", ["NEEDS_TRIAGE", "RECOVERING"])
def test_abort_puts_to_abort_endpoint(status):
    api = MagicMock()
    api.put.return_value = {"execution_id": "x1", "overall_status": status}
    result = WorkflowExecutionService(api, "wf-1").abort("x1")
    api.put.assert_called_once_with(
        "/v1/workflows/wf-1/executions/x1/abort", dict, json_data={}
    )
    assert result == {"execution_id": "x1", "overall_status": status}


@pytest.mark.parametrize("status", ["NEEDS_TRIAGE", "RECOVERING"])
def test_abort_through_real_handler_sends_request_and_parses_body(status):
    body = {"execution_id": "x1", "overall_status": status}
    with patch("requests.put", return_value=_response(200, body)) as put:
        result = _service().abort("x1")
    assert put.call_args.kwargs["url"].endswith(
        "/v1/workflows/wf-1/executions/x1/abort"
    )
    assert result == body
