"""Unit tests for the direct tool invocation call (POST /v1/tools/{tool_name}/invoke)."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.tool import ToolInvokeRequest, ToolInvokeResponse
from codemie_sdk.services.tool import ToolService


@pytest.fixture
def service():
    return ToolService("https://api.example.com", "token")


class TestInvoke:
    def test_posts_request_and_parses_output(self, service):
        response = MagicMock()
        response.status_code = 200
        response.content = b'{"output": "hi"}'
        response.json.return_value = {"output": "hi"}

        with patch("codemie_sdk.utils.http.requests.post") as post:
            post.return_value = response
            result = service.invoke(
                "echo_tool",
                ToolInvokeRequest(project="demo", tool_args={"text": "hi"}),
            )

        assert post.call_args.kwargs["url"].endswith("/v1/tools/echo_tool/invoke")
        assert post.call_args.kwargs["json"] == {
            "project": "demo",
            "tool_args": {"text": "hi"},
            "tool_attributes": {},
        }
        assert isinstance(result, ToolInvokeResponse)
        assert result.output == "hi"
        assert result.error is None

    def test_raises_http_error_on_403(self, service):
        response = MagicMock()
        response.status_code = 403
        response.raise_for_status.side_effect = requests.HTTPError(response=response)

        with patch("codemie_sdk.utils.http.requests.post") as post:
            post.return_value = response
            with pytest.raises(requests.HTTPError):
                service.invoke("blocked_tool", ToolInvokeRequest(project="demo"))
