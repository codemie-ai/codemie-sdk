"""Tests for the disable_cache flag on chat, workflow execution and resume, and cache token fields."""

from unittest.mock import MagicMock

import pytest

from codemie_sdk.models.assistant import AssistantChatRequest
from codemie_sdk.models.common import TokensUsage
from codemie_sdk.models.workflow import WorkflowExecution
from codemie_sdk.services.workflow_execution import WorkflowExecutionService


@pytest.mark.parametrize("value", [True, False])
def test_chat_request_dumps_disable_cache_when_set(value):
    request = AssistantChatRequest(text="hi", disable_cache=value)

    assert request.model_dump(exclude_none=True)["disable_cache"] is value


def test_chat_request_omits_disable_cache_by_default():
    assert "disable_cache" not in AssistantChatRequest(text="hi").model_dump(
        exclude_none=True
    )


@pytest.mark.parametrize("value", [True, False])
def test_workflow_execution_create_sends_disable_cache(value):
    api = MagicMock()

    WorkflowExecutionService(api, "wf-1").create(user_input="go", disable_cache=value)

    assert api.post.call_args.kwargs["json_data"]["disable_cache"] is value


def test_workflow_execution_create_omits_disable_cache_by_default():
    api = MagicMock()

    WorkflowExecutionService(api, "wf-1").create(user_input="go")

    assert "disable_cache" not in api.post.call_args.kwargs["json_data"]


@pytest.mark.parametrize("value", [True, False])
def test_resume_sends_disable_cache_query_flag(value):
    api = MagicMock()

    WorkflowExecutionService(api, "wf-1").resume("exec-1", disable_cache=value)

    assert api.put.call_args.args[0] == "/v1/workflows/wf-1/executions/exec-1/resume"
    assert api.put.call_args.kwargs["params"] == {
        "propagate_headers": False,
        "disable_cache": value,
    }


def test_resume_omits_disable_cache_by_default():
    api = MagicMock()

    WorkflowExecutionService(api, "wf-1").resume("exec-1")

    assert api.put.call_args.kwargs["params"] == {"propagate_headers": False}


def test_tokens_usage_keeps_cache_token_fields():
    usage = TokensUsage.model_validate(
        {
            "input_tokens": 4450,
            "output_tokens": 4,
            "cached_tokens": 1200,
            "cache_creation_tokens": 4447,
            "money_spent": 0.018,
        }
    )

    assert usage.cached_tokens == 1200
    assert usage.cache_creation_tokens == 4447


def test_tokens_usage_cache_fields_default_to_none():
    usage = TokensUsage.model_validate({"input_tokens": 10})

    assert usage.cached_tokens is None
    assert usage.cache_creation_tokens is None


def test_workflow_execution_parses_cache_tokens():
    execution = WorkflowExecution.model_validate(
        {
            "id": "exec-1",
            "execution_id": "exec-1",
            "workflow_id": "wf-1",
            "prompt": "go",
            "overall_status": "Succeeded",
            "date": "2026-01-01T00:00:00",
            "update_date": None,
            "created_by": {"user_id": "u-1", "username": "user", "name": "User"},
            "tokens_usage": {"cached_tokens": 0, "cache_creation_tokens": 4447},
        }
    )

    assert execution.tokens_usage.cache_creation_tokens == 4447
