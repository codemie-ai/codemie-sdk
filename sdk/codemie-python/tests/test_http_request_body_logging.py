"""Request bodies must not reach DEBUG logs with their values."""

import logging
from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.utils.http import ApiRequestHandler

# Placeholder values standing in for credentials; the test checks they stay out of logs.
HEADER_VALUE = "placeholder-header"
ENV_VALUE = "placeholder-env"

BODY = {
    "mcp_server": {
        "name": "test-server",
        "config": {
            "url": "https://mcp.example.com",
            "headers": {"X-Custom": HEADER_VALUE},
            "env": {"SERVICE_URL": ENV_VALUE},
        },
    },
    "assistant_id": "assistant-1",
}


def _ok_response():
    response = MagicMock()
    response.status_code = 200
    response.content = b"{}"
    response.json.return_value = {}
    response.raise_for_status.return_value = None
    return response


@pytest.mark.parametrize("method", ["post", "put", "patch"])
def test_request_body_values_are_not_logged(method, caplog):
    handler = ApiRequestHandler("https://api.example.com", token="token")

    with patch(f"codemie_sdk.utils.http.requests.{method}") as send:
        send.return_value = _ok_response()
        with caplog.at_level(logging.DEBUG, logger="codemie_sdk.utils.http"):
            getattr(handler, method)(
                "/v1/assistants/mcp/test", dict, json_data=BODY, wrap_response=False
            )

    assert HEADER_VALUE not in caplog.text
    assert ENV_VALUE not in caplog.text
    assert "fields=['assistant_id', 'mcp_server']" in caplog.text
    # The transmitted payload is unchanged.
    assert send.call_args.kwargs["json"] == BODY
