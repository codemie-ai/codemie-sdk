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
            data={"ignored": True},
            extra_headers={"X-Hub-Signature-256": "sha256=abc"},
            raw_body=body,
        )

    kwargs = post.call_args.kwargs
    assert kwargs["data"] == body
    assert kwargs["json"] is None
    assert kwargs["headers"]["X-Hub-Signature-256"] == "sha256=abc"
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert "Authorization" not in kwargs["headers"]
