"""Unit tests for the SSE error types and request fields."""

import pytest

from codemie_sdk.exceptions import (
    ApiError,
    CodeMieError,
    NotFoundError,
    SseAuthenticationError,
    SseForbiddenError,
    SseNetworkError,
    SseNotFoundError,
    SseStreamError,
)
from codemie_sdk.models.assistant import AssistantChatRequest
from codemie_sdk.models.conversation import ConversationMessageRequest
from codemie_sdk.models.workflow_execution_payload import (
    WorkflowExecutionCreateRequest,
)


def test_assistant_body_unchanged_when_fields_unset():
    body = AssistantChatRequest(text="hi", conversation_id="c").model_dump(
        exclude_none=True, by_alias=True
    )
    assert "stream_format" not in body
    assert body["stream"] is False


def test_assistant_body_carries_stream_format():
    body = AssistantChatRequest(
        text="hi", conversation_id="c", stream=True, stream_format="sse"
    ).model_dump(exclude_none=True, by_alias=True)
    assert body["stream_format"] == "sse"


def test_workflow_body_unchanged_when_fields_unset():
    body = WorkflowExecutionCreateRequest(user_input="x").model_dump(exclude_none=True)
    assert "stream" not in body
    assert "stream_format" not in body


def test_workflow_body_carries_stream_fields():
    body = WorkflowExecutionCreateRequest(
        user_input="x", stream=True, stream_format="sse"
    ).model_dump(exclude_none=True)
    assert body["stream"] is True
    assert body["stream_format"] == "sse"


def test_conversation_message_body_unchanged_when_unset():
    body = ConversationMessageRequest(text="hi").model_dump(exclude_none=True)
    assert "stream_format" not in body


def test_stream_format_rejects_other_values():
    with pytest.raises(ValueError):
        AssistantChatRequest(text="hi", stream_format="xml")


@pytest.mark.parametrize(
    "cls,status",
    [
        (SseAuthenticationError, 401),
        (SseForbiddenError, 403),
        (SseNotFoundError, 404),
        (SseStreamError, 429),
    ],
)
def test_stream_errors_are_api_errors(cls, status):
    err = cls("boom", status_code=status)
    assert isinstance(err, ApiError)
    assert err.status_code == status
    with pytest.raises(ApiError):
        raise err


def test_subclasses_extend_stream_error():
    for cls in (SseAuthenticationError, SseForbiddenError, SseNotFoundError):
        assert issubclass(cls, SseStreamError)


def test_sse_not_found_is_not_not_found_error():
    assert not issubclass(SseNotFoundError, NotFoundError)


def test_network_error_is_codemie_error_only():
    assert issubclass(SseNetworkError, CodeMieError)
    assert not issubclass(SseNetworkError, ApiError)
