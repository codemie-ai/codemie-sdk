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

"""Unit tests for WebhookService."""

from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.services.webhook import WebhookService


def _service() -> WebhookService:
    return WebhookService("https://api.example.com", "token")


def _ok_response() -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    return response


def test_trigger_sends_json_payload_by_default():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response()
        _service().trigger("hook-1", data={"a": 1})

    kwargs = post.call_args.kwargs
    assert kwargs["url"] == "https://api.example.com/v1/webhooks/hook-1"
    assert kwargs["json"] == {"a": 1}
    assert kwargs["data"] is None
    assert "Authorization" not in kwargs["headers"]


def test_trigger_raw_body_is_sent_byte_for_byte():
    body = b'{"a":   1,"b":[1,2]}'
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response()
        _service().trigger(
            "hook-1",
            extra_headers={"X-Hub-Signature-256": "sha256=abc"},
            raw_body=body,
        )

    kwargs = post.call_args.kwargs
    assert kwargs["data"] == body
    assert kwargs["json"] is None
    assert kwargs["headers"]["X-Hub-Signature-256"] == "sha256=abc"
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert "Authorization" not in kwargs["headers"]


def test_trigger_rejects_data_together_with_raw_body():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        with pytest.raises(ValueError, match="pass either data or raw_body, not both"):
            _service().trigger("hook-1", data={"a": 1}, raw_body=b"{}")

    post.assert_not_called()


def test_trigger_str_raw_body_is_encoded_as_utf8():
    body = '{"price": "5\u20ac", "name": "caf\u00e9"}'
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response()
        _service().trigger("hook-1", raw_body=body)

    kwargs = post.call_args.kwargs
    assert kwargs["data"] == body.encode("utf-8")
    assert kwargs["json"] is None


def test_trigger_empty_raw_body_takes_the_raw_path():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response()
        _service().trigger("hook-1", raw_body=b"")

    kwargs = post.call_args.kwargs
    assert kwargs["data"] == b""
    assert kwargs["json"] is None


def test_trigger_raw_body_content_type_can_be_overridden():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response()
        _service().trigger(
            "hook-1",
            extra_headers={"Content-Type": "application/x-www-form-urlencoded"},
            raw_body=b"payload=%7B%7D",
        )

    kwargs = post.call_args.kwargs
    assert kwargs["headers"]["Content-Type"] == "application/x-www-form-urlencoded"
    assert kwargs["data"] == b"payload=%7B%7D"


def test_trigger_sends_default_payload_when_nothing_is_given():
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response()
        _service().trigger("hook-1")

    kwargs = post.call_args.kwargs
    assert kwargs["json"] == {"test": "data"}
    assert kwargs["data"] is None
