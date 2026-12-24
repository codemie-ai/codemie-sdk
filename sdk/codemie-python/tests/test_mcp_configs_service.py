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

"""Unit tests for the global MCP configs service (list, clone, update, delete)."""

import json
from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.mcp_config import (
    MCPConfigCloneRequest,
    MCPConfigListResponse,
    MCPConfigResponse,
    MCPConfigUpdateRequest,
    MCPServerConfigData,
)
from codemie_sdk.services.mcp_configs import MCPConfigsService

_CONFIG = {"id": "cfg-1", "name": "server-a", "is_public": True, "is_system": False}


def _ok(body: dict, status_code: int = 200) -> MagicMock:
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = body
    return response


@pytest.fixture
def service():
    return MCPConfigsService("https://api.example.com", "token")


class TestListResponse:
    def test_reads_configs_key(self):
        parsed = MCPConfigListResponse(configs=[_CONFIG], total=1, page=0, per_page=20)
        assert [c.id for c in parsed.configs] == ["cfg-1"]

    def test_unknown_data_key_is_ignored(self):
        assert MCPConfigListResponse(data=[_CONFIG]).configs == []


class TestList:
    def test_returns_configs_from_response(self, service):
        body = {"configs": [_CONFIG], "total": 1, "page": 0, "per_page": 100}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            result = service.list(per_page=100, search="server-a")

        assert [c.id for c in result] == ["cfg-1"]
        assert get.call_args.kwargs["params"] == {
            "page": 0,
            "per_page": 100,
            "search": "server-a",
        }

    def test_sort_by_usage_is_sent(self, service):
        body = {"configs": [], "total": 0, "page": 0, "per_page": 20}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            service.list(sort_by_usage="desc")

        assert get.call_args.kwargs["params"]["sort_by_usage"] == "desc"

    def test_sort_by_usage_unset_is_not_sent(self, service):
        body = {"configs": [], "total": 0, "page": 0, "per_page": 20}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            service.list()

        assert get.call_args.kwargs["params"] == {"page": 0, "per_page": 20}

    def test_empty_page_returns_empty_list(self, service):
        body = {"configs": [], "total": 0, "page": 0, "per_page": 20}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            assert service.list() == []


class TestClone:
    def test_posts_form_payload_to_clone_endpoint(self, service):
        request = MCPConfigCloneRequest(
            name="server-a-copy",
            description="edited",
            categories=["AI"],
            config=MCPServerConfigData(url="https://mcp.example.com/mcp"),
        )
        with patch("codemie_sdk.utils.http.requests.post") as post:
            post.return_value = _ok(
                dict(_CONFIG, id="cfg-2", name="server-a-copy"), 201
            )
            result = service.clone("cfg-1", request)

        assert post.call_args.kwargs["url"].endswith("/v1/mcp-configs/cfg-1/clone")
        sent = post.call_args.kwargs["json"]
        assert sent["name"] == "server-a-copy"
        assert sent["categories"] == ["AI"]
        assert sent["config"]["url"] == "https://mcp.example.com/mcp"
        assert isinstance(result, MCPConfigResponse)
        assert result.id == "cfg-2"

    def test_request_has_no_visibility_fields(self):
        fields = MCPConfigCloneRequest.model_fields
        assert "is_public" not in fields
        assert "is_system" not in fields


class TestUpdate:
    def test_puts_only_provided_fields(self, service):
        with patch("codemie_sdk.utils.http.requests.put") as put:
            put.return_value = _ok(dict(_CONFIG, description="changed"))
            result = service.update(
                "cfg-1", MCPConfigUpdateRequest(description="changed")
            )

        assert put.call_args.kwargs["url"].endswith("/v1/mcp-configs/cfg-1")
        assert put.call_args.kwargs["json"] == {"description": "changed"}
        assert result.id == "cfg-1"

    def test_false_flag_is_sent(self, service):
        with patch("codemie_sdk.utils.http.requests.put") as put:
            put.return_value = _ok(dict(_CONFIG, is_public=False))
            service.update("cfg-1", MCPConfigUpdateRequest(is_public=False))

        assert put.call_args.kwargs["json"] == {"is_public": False}


class TestDelete:
    def test_returns_response_body(self, service):
        with patch("codemie_sdk.utils.http.requests.delete") as delete:
            delete.return_value = _ok({"status": "deleted", "id": "cfg-1"})
            result = service.delete("cfg-1")

        assert delete.call_args.kwargs["url"].endswith("/v1/mcp-configs/cfg-1")
        assert result == {"status": "deleted", "id": "cfg-1"}

    def test_conflict_reaches_caller_as_http_error(self, service):
        body = {
            "error": {
                "message": "Cannot delete MCP configuration in use: Assistants 2, Skills 1, Workflows 0",
                "details": {
                    "linked_assistants_count": 2,
                    "linked_skills_count": 1,
                    "linked_workflows_count": 0,
                },
                "help": "Remove this MCP server from all assistants, skills and workflows before deleting",
            }
        }
        response = requests.Response()
        response.status_code = 409
        response._content = json.dumps(body).encode()
        with patch("codemie_sdk.utils.http.requests.delete") as delete:
            delete.return_value = response
            with pytest.raises(requests.HTTPError) as exc:
                service.delete("cfg-1")

        assert exc.value.response.status_code == 409
        assert exc.value.response.json() == body
        assert exc.value.response.json()["error"]["details"] == {
            "linked_assistants_count": 2,
            "linked_skills_count": 1,
            "linked_workflows_count": 0,
        }


class TestLinkedCounts:
    def test_usage_count_from_old_backend_is_still_parsed(self):
        with pytest.warns(DeprecationWarning, match="linked_assistants_count"):
            config = MCPConfigResponse.model_validate(dict(_CONFIG, usage_count=7))
            assert config.usage_count == 7

    def test_usage_count_defaults_to_zero_on_new_backend(self):
        config = MCPConfigResponse.model_validate(_CONFIG)
        with pytest.warns(DeprecationWarning, match="linked_assistants_count"):
            assert config.usage_count == 0

    def test_counts_parse_from_response_body(self, service):
        body = dict(
            _CONFIG,
            linked_assistants_count=3,
            linked_skills_count=0,
            linked_workflows_count=2,
        )
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            result = service.get("cfg-1")

        assert (
            result.linked_assistants_count,
            result.linked_skills_count,
            result.linked_workflows_count,
        ) == (3, 0, 2)

    def test_explicit_null_counts_are_none(self, service):
        body = dict(
            _CONFIG,
            linked_assistants_count=None,
            linked_skills_count=None,
            linked_workflows_count=None,
        )
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            result = service.get("cfg-1")

        assert result.linked_assistants_count is None
        assert result.linked_skills_count is None
        assert result.linked_workflows_count is None

    def test_counts_are_read_from_the_response(self):
        parsed = MCPConfigResponse(
            **_CONFIG,
            linked_assistants_count=2,
            linked_skills_count=0,
            linked_workflows_count=1,
        )
        assert (
            parsed.linked_assistants_count,
            parsed.linked_skills_count,
            parsed.linked_workflows_count,
        ) == (2, 0, 1)

    def test_counts_default_to_none(self):
        parsed = MCPConfigResponse(**_CONFIG)
        assert parsed.linked_assistants_count is None
        assert parsed.linked_skills_count is None
        assert parsed.linked_workflows_count is None


class TestListPage:
    def test_returns_page_with_total_and_sends_sort(self, service):
        body = {"configs": [_CONFIG], "total": 4, "page": 1, "per_page": 1}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            result = service.list_page(
                page=1, per_page=1, search="server", sort_by_usage="desc"
            )

        assert isinstance(result, MCPConfigListResponse)
        assert result.total == 4
        assert [c.id for c in result.configs] == ["cfg-1"]
        assert get.call_args.kwargs["params"] == {
            "page": 1,
            "per_page": 1,
            "search": "server",
            "sort_by_usage": "desc",
        }

    def test_unset_options_are_not_sent(self, service):
        body = {"configs": [], "total": 0, "page": 0, "per_page": 20}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            service.list_page()

        assert get.call_args.kwargs["params"] == {"page": 0, "per_page": 20}

    def test_category_is_sent(self, service):
        body = {"configs": [], "total": 0, "page": 0, "per_page": 20}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            service.list_page(category="dev-tools")

        assert get.call_args.kwargs["params"]["category"] == "dev-tools"

    def test_name_sort_is_sent(self, service):
        body = {"configs": [], "total": 0, "page": 0, "per_page": 20}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            service.list_page(sort_by="name", sort_order="desc")

        assert get.call_args.kwargs["params"] == {
            "page": 0,
            "per_page": 20,
            "sort_by": "name",
            "sort_order": "desc",
        }

    def test_list_returns_configs_of_list_page(self, service):
        page = MCPConfigListResponse(configs=[_CONFIG], total=1, page=0, per_page=5)
        with patch.object(service, "list_page", return_value=page) as list_page:
            result = service.list(page=0, per_page=5, search="server")

        list_page.assert_called_once_with(
            page=0, per_page=5, search="server", sort_by_usage=None
        )
        assert [c.id for c in result] == ["cfg-1"]
