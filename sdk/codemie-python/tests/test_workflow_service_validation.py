"""Tests for typed save results, the typed contract error and dry-run."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.workflow import (
    Workflow,
    WorkflowCreateRequest,
    WorkflowUpdateRequest,
)
from codemie_sdk.models.workflow_validation import (
    OUTCOME_UNVERIFIED,
    OUTCOME_ERROR,
    OUTCOME_WARNING,
    ContractValidationError,
    WorkflowDryRunResult,
    WorkflowSaveResult,
)
from codemie_sdk.services.workflow import WorkflowService

URL = "http://localhost:8080"

ISSUE = {
    "id": "i1",
    "message": "field missing",
    "path": "$.a",
    "details": {"k": "v"},
    "state_id": "s1",
    "config_line": 7,
    "config_path": "states[0]",
    "config_section": "states",
    "outcome": "ERROR",
    "meta": {"label": "Input", "strict_source": "workflow"},
    "kind": "missing_field",
}
COVERAGE = {
    "validated_states": 1,
    "total_states": 3,
    "uncovered_state_ids": ["s2", "s3"],
    "analysed": True,
    "cap_reached": False,
}
CONTRACT_BODY = {
    "error": {
        "message": "Workflow Configuration error",
        "details": {
            "error_type": "contract_validation",
            "message": "bad",
            "errors": [ISSUE],
            "warnings": [{"id": "w1", "outcome": OUTCOME_WARNING}],
            "coverage": COVERAGE,
            "warnings_truncated": 2,
        },
    }
}


def _resp(status: int, body=None, text: str | None = None) -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status
    if text is not None:
        resp.content = text.encode()
        resp.json.side_effect = ValueError("not json")
    else:
        resp.content = b"{}"
        resp.json.return_value = body
    if status >= 400:
        err = requests.HTTPError(f"{status}", response=resp)
        resp.raise_for_status.side_effect = err
    else:
        resp.raise_for_status.return_value = None
    return resp


def _service() -> WorkflowService:
    return WorkflowService(URL, "tok")


def _create_req(yaml_config: str = "states: []") -> WorkflowCreateRequest:
    return WorkflowCreateRequest(
        name="n", description="d", project="p", yaml_config=yaml_config
    )


def _update_req(yaml_config: str = "states: []") -> WorkflowUpdateRequest:
    return WorkflowUpdateRequest(
        name="n", description="d", project="p", yaml_config=yaml_config
    )


SAVE_BODY = {
    "message": "ok",
    "data": {"id": "wf-1", "name": "n"},
    "warnings": [
        {"id": "w1", "outcome": OUTCOME_WARNING},
        {"id": "u1", "outcome": OUTCOME_UNVERIFIED},
    ],
    "coverage": COVERAGE,
}


def test_create_returns_typed_result_with_warnings_and_coverage():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, SAVE_BODY)
        result = _service().create_workflow(_create_req())
    assert isinstance(result, WorkflowSaveResult)
    assert [w.outcome for w in result.warnings] == [OUTCOME_WARNING, OUTCOME_UNVERIFIED]
    assert result.coverage.total_states == 3
    assert result["id"] == "wf-1"
    assert result.id == "wf-1"
    assert getattr(result, "id", None) == "wf-1"
    assert getattr(result, "missing", None) is None
    assert result.warnings_truncated == 0


def test_update_returns_typed_result_with_warnings_and_coverage():
    with patch("codemie_sdk.utils.http.requests.put") as put:
        put.return_value = _resp(200, SAVE_BODY)
        result = _service().update("wf-1", _update_req())
    assert isinstance(result, WorkflowSaveResult)
    assert len(result.warnings) == 2
    assert result.coverage.uncovered_state_ids == ["s2", "s3"]
    assert result["id"] == "wf-1"
    assert result.id == "wf-1"
    assert getattr(result, "id", None) == "wf-1"
    assert getattr(result, "missing", None) is None


MALFORMED_BODIES = [
    pytest.param(
        {"warnings": [{"id": 5, "outcome": OUTCOME_WARNING}, {"id": "ok"}]},
        ["ok"],
        id="issue-with-int-id",
    ),
    pytest.param({"warnings": "not-a-list"}, [], id="warnings-is-a-string"),
    pytest.param({"warnings": 3}, [], id="warnings-is-an-int"),
    pytest.param({"warnings": {"id": "w1"}}, [], id="warnings-is-a-dict"),
    pytest.param({"warnings": ["x", None, {"id": "ok"}]}, ["ok"], id="bad-entries"),
    pytest.param({"coverage": {"validated_states": "many"}}, [], id="bad-coverage"),
    pytest.param({"warnings_truncated": "lots"}, [], id="bad-truncated-count"),
]


@pytest.mark.parametrize("extra, expected_ids", MALFORMED_BODIES)
def test_create_does_not_raise_after_a_successful_save(extra, expected_ids):
    body = {"message": "ok", "data": {"id": "wf-1"}, **extra}
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, body)
        result = _service().create_workflow(_create_req())
    assert result["id"] == "wf-1"
    assert [w.id for w in result.warnings] == expected_ids
    assert result.warnings_truncated == 0
    if "coverage" in extra:
        assert result.coverage is None
    assert post.call_count == 1


@pytest.mark.parametrize("extra, expected_ids", MALFORMED_BODIES)
def test_update_does_not_raise_after_a_successful_save(extra, expected_ids):
    body = {"message": "ok", "data": {"id": "wf-1"}, **extra}
    with patch("codemie_sdk.utils.http.requests.put") as put:
        put.return_value = _resp(200, body)
        result = _service().update("wf-1", _update_req())
    assert result["id"] == "wf-1"
    assert [w.id for w in result.warnings] == expected_ids
    assert result.warnings_truncated == 0
    if "coverage" in extra:
        assert result.coverage is None
    assert put.call_count == 1


def test_save_with_truncated_count_exposes_it():
    body = {**SAVE_BODY, "warnings_truncated": 2}
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, body)
        result = _service().create_workflow(_create_req())
    assert result.warnings_truncated == 2


def test_default_save_sends_no_error_format():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, SAVE_BODY)
        _service().create_workflow(_create_req())
    assert not (post.call_args.kwargs.get("params") or {}).get("error_format")


def test_typed_errors_sends_error_format_json_on_create_and_update():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, SAVE_BODY)
        _service().create_workflow(_create_req(), typed_errors=True)
    assert post.call_args.kwargs["params"] == {"error_format": "json"}
    with patch("codemie_sdk.utils.http.requests.put") as put:
        put.return_value = _resp(200, SAVE_BODY)
        _service().update("wf-1", _update_req(), typed_errors=True)
    assert put.call_args.kwargs["params"] == {"error_format": "json"}


def _assert_typed(exc: ContractValidationError):
    assert isinstance(exc, requests.HTTPError)
    assert len(exc.errors) == 1
    issue = exc.errors[0]
    assert issue.id == "i1"
    assert issue.message == "field missing"
    assert issue.path == "$.a"
    assert issue.details == {"k": "v"}
    assert issue.state_id == "s1"
    assert issue.config_line == 7
    assert issue.config_path == "states[0]"
    assert issue.config_section == "states"
    assert issue.outcome == OUTCOME_ERROR
    assert issue.meta.label == "Input"
    assert issue.meta.strict_source == "workflow"
    assert issue.kind == "missing_field"
    assert exc.warnings[0].id == "w1"
    assert exc.coverage.validated_states == 1
    assert exc.coverage.uncovered_state_ids == ["s2", "s3"]
    assert exc.warnings_truncated == 2
    assert isinstance(exc.__cause__, requests.HTTPError)


def test_create_contract_400_raises_typed_error():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(400, CONTRACT_BODY)
        with pytest.raises(ContractValidationError) as info:
            _service().create_workflow(_create_req(), typed_errors=True)
    _assert_typed(info.value)


def test_update_contract_400_raises_typed_error():
    with patch("codemie_sdk.utils.http.requests.put") as put:
        put.return_value = _resp(400, CONTRACT_BODY)
        with pytest.raises(ContractValidationError) as info:
            _service().update("wf-1", _update_req(), typed_errors=True)
    _assert_typed(info.value)


def test_contract_400_without_opt_in_still_is_plain_when_not_requested():
    # Without typed_errors the backend sends the string form; a non-JSON-detail
    # 400 stays a plain HTTPError.
    body = {"error": {"message": "x", "details": "<br>boom"}}
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(400, body)
        with pytest.raises(requests.HTTPError) as info:
            _service().create_workflow(_create_req())
    assert not isinstance(info.value, ContractValidationError)


def test_dry_run_posts_validate_with_error_format_and_returns_result():
    body = {
        "message": "valid",
        "warnings": [{"id": "w1", "outcome": OUTCOME_WARNING}],
        "warnings_truncated": 2,
    }
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, body)
        result = _service().dry_run_workflow(
            "states: []", "p", mode="Sequential", name="n", description="d"
        )
    assert post.call_args.kwargs["url"].endswith("/v1/workflows/validate")
    assert post.call_args.kwargs["params"] == {"error_format": "json"}
    sent = post.call_args.kwargs["json"]
    assert sent == {
        "yaml_config": "states: []",
        "project": "p",
        "mode": "Sequential",
        "name": "n",
        "description": "d",
    }
    assert isinstance(result, WorkflowDryRunResult)
    assert result
    assert result.warnings[0].id == "w1"
    assert result.warnings_truncated == 2


def test_dry_run_omits_unset_optionals():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, {"message": "valid"})
        _service().dry_run_workflow("y: 1", "p")
    assert post.call_args.kwargs["json"] == {"yaml_config": "y: 1", "project": "p"}


def test_dry_run_contract_400_always_typed():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(400, CONTRACT_BODY)
        with pytest.raises(ContractValidationError) as info:
            _service().dry_run_workflow("y: 1", "p")
    _assert_typed(info.value)


def test_dry_run_saved_posts_workflow_validate_with_error_format_and_returns_result():
    body = {
        "message": "valid",
        "warnings": [{"id": "w1", "outcome": OUTCOME_WARNING}],
        "coverage": COVERAGE,
        "warnings_truncated": 2,
    }
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, body)
        result = _service().dry_run_saved_workflow("wf-1", _update_req("y: 1"))
    assert post.call_args.kwargs["url"].endswith("/v1/workflows/wf-1/validate")
    assert post.call_args.kwargs["params"] == {"error_format": "json"}
    assert post.call_args.kwargs["json"] == _update_req("y: 1").model_dump(
        exclude_none=True
    )
    assert isinstance(result, WorkflowDryRunResult)
    assert result
    assert result.warnings[0].id == "w1"
    assert result.coverage.uncovered_state_ids == ["s2", "s3"]
    assert result.warnings_truncated == 2


def test_dry_run_saved_contract_400_always_typed():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(400, CONTRACT_BODY)
        with pytest.raises(ContractValidationError) as info:
            _service().dry_run_saved_workflow("wf-1", _update_req())
    _assert_typed(info.value)


@pytest.mark.parametrize(
    "status,body,text",
    [
        (
            400,
            {
                "error": {
                    "message": "x",
                    "details": {"error_type": "parsing", "message": "m"},
                }
            },
            None,
        ),
        (400, None, "<html>bad gateway</html>"),
        (500, CONTRACT_BODY, None),
        (404, {"detail": "nope"}, None),
    ],
)
def test_other_failures_raise_plain_http_error(status, body, text):
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(status, body, text)
        with pytest.raises(requests.HTTPError) as info:
            _service().dry_run_workflow("y: 1", "p")
    assert not isinstance(info.value, ContractValidationError)
    assert info.value.response.status_code == status


def test_http_error_without_response_reraised_unchanged():
    original = requests.HTTPError("400")
    service = _service()
    service._api = MagicMock()
    service._api.post.side_effect = original
    with pytest.raises(requests.HTTPError) as info:
        service.create_workflow(_create_req(), typed_errors=True)
    assert info.value is original


YAML_ROUND_TRIP = """\
assistants:
  - id: a1
    assistant_id: x
states:
  - id: s1
    assistant_id: a1
    task: t
    input_schema:
      type: object
    save_validation: strict
    require_input_contracts: true
    runtime_validation: warn
"""


def test_yaml_config_round_trips_contract_keys_through_save_and_read():
    # runtime_validation depends on an unmerged backend branch.
    sent = {}

    def fake_post(**kwargs):
        sent["create"] = kwargs["json"]["yaml_config"]
        return _resp(200, {"message": "ok", "data": {"id": "wf-1"}})

    def fake_put(**kwargs):
        sent["update"] = kwargs["json"]["yaml_config"]
        return _resp(200, {"message": "ok", "data": {"id": "wf-1"}})

    def fake_get(**kwargs):
        return _resp(
            200,
            {
                "id": "wf-1",
                "name": "n",
                "project": "p",
                "yaml_config": sent["create"],
            },
        )

    service = _service()
    with (
        patch("codemie_sdk.utils.http.requests.post", side_effect=fake_post),
        patch("codemie_sdk.utils.http.requests.put", side_effect=fake_put),
        patch("codemie_sdk.utils.http.requests.get", side_effect=fake_get),
    ):
        service.create_workflow(_create_req(YAML_ROUND_TRIP))
        service.update("wf-1", _update_req(YAML_ROUND_TRIP))
        wf = service.get("wf-1")
    assert isinstance(wf, Workflow)
    for text in (sent["create"], sent["update"], wf.yaml_config):
        for key in (
            "input_schema",
            "save_validation",
            "require_input_contracts",
            "runtime_validation",
        ):
            assert key in text
        assert text == YAML_ROUND_TRIP


def test_strict_source_constants_match_backend_values():
    from codemie_sdk.models import workflow_validation as wv

    assert wv.STRICT_SOURCE_WORKFLOW == "workflow"
    assert wv.STRICT_SOURCE_STATE == "state"
    assert not hasattr(wv, "STRICT_SOURCE_INPUT_SCHEMA")


def test_save_result_behaves_like_a_dict_over_data():
    result = WorkflowSaveResult({"id": "wf-1", "name": "n"})
    assert dict(result) == {"id": "wf-1", "name": "n"}
    assert list(result) == ["id", "name"]
    assert len(result) == 2
    assert list(result.items()) == [("id", "wf-1"), ("name", "n")]
    assert list(result.values()) == ["wf-1", "n"]


def test_default_save_results_behave_like_the_old_dict():
    import json

    data = {"id": "wf-1", "name": "n"}
    body = {"message": "ok", "data": data, "warnings_truncated": 2}
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _resp(200, body)
        created = _service().create_workflow(_create_req())
    with patch("codemie_sdk.utils.http.requests.put") as put:
        put.return_value = _resp(200, body)
        updated = _service().update("wf-1", _update_req())
    for result in (created, updated):
        assert isinstance(result, dict)
        assert result == data
        assert json.loads(json.dumps(result)) == data
        assert result.data == data
        assert result.message == "ok"
        assert result.warnings == []
        assert result.coverage is None
        assert result.warnings_truncated == 2
