# Copyright 2026 EPAM Systems, Inc. ("EPAM")
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for SchedulerService."""

from unittest.mock import MagicMock, patch

from codemie_sdk.services.scheduler import SchedulerService

_BODY = {
    "items": [
        {
            "id": "scheduler-1",
            "name": "Nightly run",
            "resource": {"id": "assistant-1", "name": "Helper", "type": "Assistant"},
            "project": {"id": "demo", "name": "demo"},
            "schedule": {
                "cron": "0 * * * *",
                "description": "Every hour",
                "timezone": "UTC",
                "nextRunAt": "2026-01-01T01:00:00+00:00",
            },
            "isEnabled": False,
            "scope": "project",
            "lastRun": None,
        }
    ],
    "pagination": {"page": 0, "per_page": 10, "total": 1, "pages": 1},
}


def _ok_response(body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.content = b"{}"
    response.json.return_value = body
    return response


def _service() -> SchedulerService:
    return SchedulerService("https://api.example.com", "token")


def test_list_sends_api_parameter_names_and_omits_owner_type_by_default():
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_BODY)
        _service().list(page=2, per_page=50)

    kwargs = get.call_args.kwargs
    assert kwargs["url"] == "https://api.example.com/v1/schedulers"
    assert kwargs["params"] == {"page": 2, "pageSize": 50}


def test_list_sends_owner_type_when_given():
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_BODY)
        _service().list(owner_type="user")

    assert get.call_args.kwargs["params"] == {
        "page": 0,
        "pageSize": 10,
        "ownerType": "user",
    }


def test_list_parses_items_and_pagination():
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_BODY)
        result = _service().list()

    item = result.items[0]
    assert item.id == "scheduler-1"
    assert item.name == "Nightly run"
    assert item.resource.type == "Assistant"
    assert item.project.name == "demo"
    assert item.is_enabled is False
    assert item.scope == "project"
    assert item.schedule.next_run_at == "2026-01-01T01:00:00+00:00"
    assert item.last_run is None
    assert result.pagination.total == 1


def test_update_sends_is_enabled_and_parses_the_item():
    with patch("codemie_sdk.utils.http.requests.patch") as patch_req:
        patch_req.return_value = _ok_response(_BODY["items"][0])
        result = _service().update("scheduler-1", is_enabled=False)

    kwargs = patch_req.call_args.kwargs
    assert kwargs["url"] == "https://api.example.com/v1/schedulers/scheduler-1"
    assert kwargs["json"] == {"isEnabled": False}
    assert result.id == "scheduler-1"
    assert result.is_enabled is False
    assert result.scope == "project"


def test_list_item_without_scope_parses_with_scope_none():
    item = {key: value for key, value in _BODY["items"][0].items() if key != "scope"}
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response({**_BODY, "items": [item]})
        result = _service().list()

    assert result.items[0].scope is None


_FILTER_OPTIONS_BODY = {
    "resources": [{"id": "assistant-1", "name": "Helper", "type": "Assistant"}],
    "projects": [{"id": "demo", "name": "demo"}],
}


def test_filter_options_omits_owner_type_by_default():
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_FILTER_OPTIONS_BODY)
        _service().filter_options()

    kwargs = get.call_args.kwargs
    assert kwargs["url"] == "https://api.example.com/v1/schedulers/filter-options"
    assert not kwargs["params"]


def test_filter_options_sends_owner_type_and_parses_the_options():
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_FILTER_OPTIONS_BODY)
        result = _service().filter_options(owner_type="project")

    assert get.call_args.kwargs["params"] == {"ownerType": "project"}
    assert result.resources[0].id == "assistant-1"
    assert result.resources[0].name == "Helper"
    assert result.projects[0].name == "demo"


_RUN_ROW = {
    "id": "run-1",
    "scheduler": {"id": "scheduler-1", "name": "Nightly run"},
    "resource": {"id": "assistant-1", "name": "Helper", "type": "Assistant"},
    "project": {"id": "demo", "name": "demo"},
    "status": "completed",
    "trigger": "manual",
    "startedAt": "2026-01-01T00:00:00+00:00",
    "finishedAt": "2026-01-01T00:00:02+00:00",
    "durationMs": 2000,
    "executionId": None,
    "error": None,
}


def _accepted_response(body: dict) -> MagicMock:
    response = _ok_response(body)
    response.status_code = 202
    return response


def test_run_posts_to_the_scheduler_run_route_and_parses_the_run():
    body = {
        "id": "run-1",
        "status": "running",
        "trigger": "manual",
        "startedAt": "2026-01-01T00:00:00+00:00",
    }
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _accepted_response(body)
        result = _service().run("scheduler-1")

    kwargs = post.call_args.kwargs
    assert kwargs["url"] == "https://api.example.com/v1/schedulers/scheduler-1/run"
    assert kwargs["json"] is None
    assert result.id == "run-1"
    assert result.status == "running"
    assert result.trigger == "manual"
    assert result.started_at == "2026-01-01T00:00:00+00:00"


def test_list_runs_sends_api_parameter_names_and_omits_scheduler_id_by_default():
    body = {
        "items": [],
        "pagination": {"page": 0, "per_page": 10, "total": 0, "pages": 0},
    }
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        _service().list_runs(page=1, per_page=20)

    kwargs = get.call_args.kwargs
    assert kwargs["url"] == "https://api.example.com/v1/scheduler-runs"
    assert kwargs["params"] == {"page": 1, "pageSize": 20}


def test_list_runs_sends_scheduler_id_and_parses_items():
    body = {
        "items": [_RUN_ROW],
        "pagination": {"page": 0, "per_page": 10, "total": 1, "pages": 1},
    }
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        result = _service().list_runs(scheduler_id="scheduler-1")

    assert get.call_args.kwargs["params"] == {
        "page": 0,
        "pageSize": 10,
        "schedulerId": "scheduler-1",
    }
    run = result.items[0]
    assert run.id == "run-1"
    assert run.trigger == "manual"
    assert run.duration_ms == 2000
    assert run.finished_at == "2026-01-01T00:00:02+00:00"
    assert run.resource.type == "Assistant"
    assert result.pagination.total == 1


def test_get_run_reads_the_run_route_and_parses_logs_and_input():
    body = {
        **_RUN_ROW,
        "schedulerConfig": {
            "cron": "0 * * * *",
            "humanReadableSchedule": "Every hour",
            "timezone": "UTC",
        },
        "input": {"task": "Do it", "triggeredBy": {"id": "user-1", "name": "User"}},
        "result": {"available": False, "content": None},
        "logs": [
            {
                "timestamp": "2026-01-01T00:00:00+00:00",
                "level": "INFO",
                "message": "Run started",
            },
            {
                "timestamp": "2026-01-01T00:00:02+00:00",
                "level": "INFO",
                "message": "Run completed",
            },
        ],
        "conversationId": "conversation-1",
        "workflowExecutionId": None,
    }
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        result = _service().get_run("run-1")

    assert (
        get.call_args.kwargs["url"] == "https://api.example.com/v1/scheduler-runs/run-1"
    )
    assert result.status == "completed"
    assert result.input["triggeredBy"]["id"] == "user-1"
    assert [entry.message for entry in result.logs] == ["Run started", "Run completed"]
    assert result.conversation_id == "conversation-1"
    assert result.workflow_execution_id is None
    assert result.scheduler_config.human_readable_schedule == "Every hour"
