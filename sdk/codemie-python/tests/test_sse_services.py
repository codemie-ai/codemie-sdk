"""Unit tests for the SSE start and resume service methods."""

from unittest.mock import MagicMock

import pytest
import requests

from codemie_sdk.exceptions import SseNotFoundError
from codemie_sdk.models.assistant import AssistantChatRequest
from codemie_sdk.services.assistant import AssistantService
from codemie_sdk.services.conversation import ConversationService
from codemie_sdk.services.workflow_execution import WorkflowExecutionService
from codemie_sdk.streaming import DEFAULT_READ_TIMEOUT, SseStream


class FakeResponse:
    def __init__(self, text: str = ""):
        self._lines = text.encode().split(b"\n")
        self.closed = False

    def iter_content(self, *args, **kwargs):
        yield from (line + b"\n" for line in self._lines)

    def close(self):
        self.closed = True


def _api(text: str = "data: [DONE]\n\n") -> MagicMock:
    api = MagicMock()
    api.request.return_value = FakeResponse(text)
    return api


def _assistant_service(api) -> AssistantService:
    svc = AssistantService.__new__(AssistantService)
    svc._api = api
    return svc


def _conversation_service(api) -> ConversationService:
    svc = ConversationService.__new__(ConversationService)
    svc._api = api
    return svc


def test_assistant_chat_sse_body_and_headers():
    api = _api()
    stream = _assistant_service(api).chat_sse(
        "a1", AssistantChatRequest(text="hi", conversation_id="c")
    )
    assert isinstance(stream, SseStream)
    args = api.request.call_args
    assert args.args[:2] == ("POST", "/v1/assistants/a1/model")
    assert args.kwargs["json_data"]["stream"] is True
    assert args.kwargs["json_data"]["stream_format"] == "sse"
    assert args.kwargs["extra_headers"]["Accept"] == "text/event-stream"
    assert args.kwargs["timeout"] == DEFAULT_READ_TIMEOUT


def test_assistant_chat_sse_does_not_mutate_request():
    request = AssistantChatRequest(text="hi", conversation_id="c")
    _assistant_service(_api()).chat_sse("a1", request, timeout=3)
    assert request.stream is False
    assert request.stream_format is None


def test_assistant_chat_sse_timeout_override():
    api = _api()
    _assistant_service(api).chat_sse(
        "a1", AssistantChatRequest(text="hi"), timeout=None
    )
    assert api.request.call_args.kwargs["timeout"] is None


def test_assistant_chat_body_unchanged():
    api = MagicMock()
    _assistant_service(api).chat("a1", AssistantChatRequest(text="hi"))
    body = api.post.call_args.kwargs["json_data"]
    assert body["stream"] is False
    assert "stream_format" not in body


def test_workflow_create_sse_body():
    api = _api()
    svc = WorkflowExecutionService(api, "w1")
    stream = svc.create_sse(user_input="go", headers={"X-Test": "1"})
    assert isinstance(stream, SseStream)
    args = api.request.call_args
    assert args.args[:2] == ("POST", "/v1/workflows/w1/executions")
    body = args.kwargs["json_data"]
    assert body["user_input"] == "go"
    assert body["stream"] is True
    assert body["stream_format"] == "sse"
    assert args.kwargs["extra_headers"] == {
        "X-Test": "1",
        "Accept": "text/event-stream",
    }


def test_workflow_create_body_unchanged():
    api = MagicMock()
    WorkflowExecutionService(api, "w1").create(user_input="go")
    body = api.post.call_args.kwargs["json_data"]
    assert "stream" not in body
    assert "stream_format" not in body


def test_workflow_stream_sse_resume_request():
    api = _api()
    WorkflowExecutionService(api, "w1").stream_sse("e1", last_event_id="9")
    args = api.request.call_args
    assert args.args[:2] == ("GET", "/v1/workflow-executions/e1/stream")
    assert args.kwargs["params"] == {"stream_format": "sse"}
    assert args.kwargs["extra_headers"] == {
        "Accept": "text/event-stream",
        "Last-Event-ID": "9",
    }


def test_conversation_stream_sse_resume_request():
    api = _api()
    _conversation_service(api).stream_sse("c1", last_event_id="4", timeout=7)
    args = api.request.call_args
    assert args.args[:2] == ("GET", "/v1/conversations/c1/stream")
    assert args.kwargs["params"] == {"stream_format": "sse"}
    assert args.kwargs["extra_headers"]["Last-Event-ID"] == "4"
    assert args.kwargs["timeout"] == 7


def test_resume_without_last_event_id_sends_no_header():
    api = _api()
    _conversation_service(api).stream_sse("c1")
    assert "Last-Event-ID" not in api.request.call_args.kwargs["extra_headers"]


def test_resume_yields_only_later_events_then_done():
    api = _api("id: 5\ndata: five\n\nid: 6\ndata: six\n\ndata: [DONE]\n\n")
    stream = _conversation_service(api).stream_sse("c1", last_event_id="4")
    assert [e.data for e in stream] == ["five", "six"]
    assert stream.done and stream.last_event_id == "6"


def test_refused_start_raises_at_the_call():
    bad = MagicMock(status_code=404)
    api = MagicMock()
    api.request.side_effect = requests.HTTPError("nope", response=bad)
    with pytest.raises(SseNotFoundError):
        _assistant_service(api).chat_sse("a1", AssistantChatRequest(text="hi"))


def test_assistant_chat_sse_converts_output_schema_class():
    from pydantic import BaseModel

    class Answer(BaseModel):
        value: str

    api = _api()
    _assistant_service(api).chat_sse(
        "a1", AssistantChatRequest(text="hi", output_schema=Answer)
    )
    body = api.request.call_args.kwargs["json_data"]
    assert body["output_schema"] == Answer.model_json_schema()
