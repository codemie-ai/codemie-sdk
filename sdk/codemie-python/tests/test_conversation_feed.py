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


"""Unit tests for the conversation feed methods of ConversationService."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.assistant import ToolCallAction
from codemie_sdk.models.conversation import (
    BaseResponse,
    ConversationDecisionRequest,
    ConversationMessageRequest,
    ConversationStateItem,
)
from codemie_sdk.services.conversation import ConversationService

_BASE = "https://api.example.com"


def _ok_response(body) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.content = b"{}"
    response.json.return_value = body
    return response


def _sse_response(lines: list[str]) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.iter_lines.return_value = iter(lines)
    return response


def _service() -> ConversationService:
    return ConversationService(_BASE, "token")


def test_send_message_posts_to_messages_route_and_streams():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response({})
        result = _service().send_message(
            "conversation-1",
            ConversationMessageRequest(text="hello", assistant_id="assistant-1"),
        )

    assert result is post.return_value
    assert (
        post.call_args.kwargs["url"]
        == f"{_BASE}/v1/conversations/conversation-1/messages"
    )
    assert post.call_args.kwargs["stream"] is True
    body = post.call_args.kwargs["json"]
    assert body["text"] == "hello"
    assert body["assistant_id"] == "assistant-1"
    assert "conversation_id" not in body


def test_get_state_parses_conversation_state_item():
    item = {
        "type": "conversation_state",
        "state": {
            "reply": "waiting",
            "can_stop": False,
            "input": "answer",
            "sources": {"assistant": {"reply": "waiting", "can_stop": False}},
        },
    }
    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(item)
        result = _service().get_state("conversation-1")

    assert (
        get.call_args.kwargs["url"] == f"{_BASE}/v1/conversations/conversation-1/state"
    )
    assert isinstance(result, ConversationStateItem)
    assert result.state.reply == "waiting"
    assert result.state.input == "answer"
    assert result.state.sources["assistant"].reply == "waiting"


def test_stop_posts_to_stop_route():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response({"message": "Conversation stopped"})
        result = _service().stop("conversation-1")

    assert (
        post.call_args.kwargs["url"] == f"{_BASE}/v1/conversations/conversation-1/stop"
    )
    assert isinstance(result, BaseResponse)
    assert result.message == "Conversation stopped"


def test_decide_posts_item_action_and_scope():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response({})
        _service().decide(
            "conversation-1",
            ConversationDecisionRequest(item_id="item-1", action=ToolCallAction.DENY),
        )

    assert (
        post.call_args.kwargs["url"]
        == f"{_BASE}/v1/conversations/conversation-1/decisions"
    )
    assert post.call_args.kwargs["stream"] is True
    assert post.call_args.kwargs["json"] == {
        "item_id": "item-1",
        "action": "deny",
        "scope": "once",
    }


def test_events_parses_blocks_and_sends_cursor_and_header():
    lines = [
        "retry: 3000",
        "",
        "event: conversation_state",
        'data: {"type": "conversation_state", "state": {"reply": "idle"}}',
        "",
        "event: decision",
        "id: cursor-1",
        'data: {"type": "decision", "item": {"item_id": "item-1"}}',
        "",
        ": keep-alive",
        "",
    ]
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _sse_response(lines)
        events = list(
            _service().events("conversation-1", cursor="c-q", last_event_id="c-h")
        )

    kwargs = request.call_args.kwargs
    assert kwargs["url"] == f"{_BASE}/v1/conversations/conversation-1/events"
    assert kwargs["params"] == {"cursor": "c-q"}
    assert kwargs["headers"]["Last-Event-ID"] == "c-h"
    assert kwargs["stream"] is True
    assert [e.retry for e in events] == [3000, None, None, None]
    assert events[1].event == "conversation_state"
    assert events[1].id is None
    assert events[1].data["state"] == {"reply": "idle"}
    assert events[2].event == "decision"
    assert events[2].id == "cursor-1"
    assert events[2].data == {"type": "decision", "item": {"item_id": "item-1"}}
    assert events[3].comment == "keep-alive"
    assert events[3].event is None
    request.return_value.close.assert_called_once()


def test_events_splits_events_of_one_page_separated_by_blank_lines():
    lines = [
        "event: conversation_state",
        'data: {"type": "conversation_state"}',
        "",
        "event: turn_frames",
        "id: cursor-2",
        'data: {"type": "turn_frames"}',
        "",
    ]
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _sse_response(lines)
        events = list(_service().events("conversation-1"))

    assert [e.event for e in events] == ["conversation_state", "turn_frames"]
    assert [e.id for e in events] == [None, "cursor-2"]
    assert request.call_args.kwargs["params"] is None
    assert "Last-Event-ID" not in request.call_args.kwargs["headers"]


def test_events_raises_on_error_status_before_iteration():
    refusal = MagicMock()
    refusal.status_code = 422
    refusal.raise_for_status.side_effect = requests.HTTPError("422 Client Error")
    with patch("codemie_sdk.utils.http.requests.request", return_value=refusal):
        with pytest.raises(requests.HTTPError):
            _service().events("conversation-1", cursor="not-a-cursor")
