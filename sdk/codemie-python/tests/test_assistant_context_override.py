"""Tests for the chat context override and the completed-only context list."""

from unittest.mock import MagicMock

import pytest

from codemie_sdk.models.assistant import AssistantChatRequest
from codemie_sdk.services.assistant import AssistantService


def test_chat_request_dumps_context_override_under_its_wire_name():
    request = AssistantChatRequest(text="hi", context_override=["ds-1", "ds-2"])

    payload = request.model_dump(exclude_none=True, by_alias=True)

    assert payload["contextOverride"] == ["ds-1", "ds-2"]
    assert "context_override" not in payload


def test_chat_request_omits_context_override_when_unset():
    payload = AssistantChatRequest(text="hi").model_dump(
        exclude_none=True, by_alias=True
    )

    assert "contextOverride" not in payload
    assert "context_override" not in payload


def test_chat_request_accepts_the_wire_name_as_input():
    request = AssistantChatRequest.model_validate(
        {"text": "hi", "contextOverride": ["ds-1"]}
    )

    assert request.context_override == ["ds-1"]


def test_chat_request_accepts_the_python_name_as_input():
    request = AssistantChatRequest(text="hi", context_override=["ds-1"])

    assert request.context_override == ["ds-1"]


def test_chat_request_keeps_an_empty_override_as_given():
    payload = AssistantChatRequest(text="hi", context_override=[]).model_dump(
        exclude_none=True, by_alias=True
    )

    assert payload["contextOverride"] == []


@pytest.mark.parametrize(
    "send",
    [
        lambda service, request: service.chat("a1", request),
        lambda service, request: service.chat_with_version("a1", 2, request),
        lambda service, request: service.chat_by_slug("slug", request),
    ],
    ids=["chat", "chat_with_version", "chat_by_slug"],
)
def test_assistant_chat_calls_send_context_override_under_its_wire_name(send):
    service = AssistantService("https://api.example.com", "token")
    service._api = MagicMock()

    send(service, AssistantChatRequest(text="hi", context_override=["ds-1"]))

    body = service._api.post.call_args.kwargs["json_data"]
    assert body["contextOverride"] == ["ds-1"]
    assert "context_override" not in body


def test_get_context_sends_completed_only_when_requested():
    service = AssistantService("https://api.example.com", "token")
    service._api = MagicMock()

    service.get_context("proj", completed_only=True)

    params = service._api.get.call_args.kwargs["params"]
    assert params == {"project_name": "proj", "completed_only": "true"}


def test_get_context_omits_completed_only_by_default():
    service = AssistantService("https://api.example.com", "token")
    service._api = MagicMock()

    service.get_context("proj")

    params = service._api.get.call_args.kwargs["params"]
    assert params == {"project_name": "proj"}
