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


"""Unit tests for the paged assistants and workflows list calls."""

import json
from unittest.mock import MagicMock, patch

from codemie_sdk.models.assistant import (
    Assistant,
    AssistantListPage,
    FullAssistantListPage,
)
from codemie_sdk.models.common import ListPagination
from codemie_sdk.models.integration import IntegrationListPagination
from codemie_sdk.models.skill import SkillPagination
from codemie_sdk.models.workflow import WorkflowListPage
from codemie_sdk.services.assistant import AssistantService
from codemie_sdk.services.workflow import WorkflowService

_PAGINATION = {"page": 1, "per_page": 1, "total": 2, "pages": 2}


def _ok(body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = body
    return response


class TestAssistantListPage:
    def test_reads_data_and_pagination(self):
        service = AssistantService("https://api.example.com", "token")
        body = {
            "data": [{"id": "a-1", "name": "first", "description": ""}],
            "pagination": _PAGINATION,
        }
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            result = service.list_page(
                page=1, per_page=1, filters={"mcp_config_ids": ["cfg-1"]}
            )

        assert isinstance(result, AssistantListPage)
        assert [a.id for a in result.data] == ["a-1"]
        assert (result.pagination.total, result.pagination.pages) == (2, 2)
        params = get.call_args.kwargs["params"]
        assert params["page"] == 1
        assert params["per_page"] == 1
        assert params["scope"] == "visible_to_user"
        assert params["minimal_response"] is True
        assert json.loads(params["filters"]) == {"mcp_config_ids": ["cfg-1"]}
        assert "sort_by" not in params

    def test_sends_sort_and_reads_full_entries(self):
        service = AssistantService("https://api.example.com", "token")
        full = {
            "id": "a-1",
            "name": "first",
            "description": "",
            "system_prompt": "be helpful",
            "project": "demo",
        }
        body = {
            "data": [full],
            "pagination": _PAGINATION,
        }
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            result = service.list_page(
                sort_by="usage", sort_order="asc", minimal_response=False
            )

        assert isinstance(result, FullAssistantListPage)
        assert isinstance(result.data[0], Assistant)
        params = get.call_args.kwargs["params"]
        assert params["sort_by"] == "usage"
        assert params["sort_order"] == "asc"
        assert params["minimal_response"] is False


class TestWorkflowListPage:
    def test_reads_data_and_pagination(self):
        service = WorkflowService("https://api.example.com", "token")
        body = {"data": [], "pagination": dict(_PAGINATION, total=0, pages=0)}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            result = service.list_page(filters={"mcp_config_ids": ["cfg-1"]})

        assert isinstance(result, WorkflowListPage)
        assert result.data == []
        assert result.pagination.total == 0
        params = get.call_args.kwargs["params"]
        assert json.loads(params["filters"]) == {"mcp_config_ids": ["cfg-1"]}
        assert "scope" not in params
        assert params["filter_by_user"] is False

    def test_sends_scope_and_filter_by_user(self):
        service = WorkflowService("https://api.example.com", "token")
        body = {"data": [], "pagination": dict(_PAGINATION, total=0, pages=0)}
        with patch("codemie_sdk.utils.http.requests.get") as get:
            get.return_value = _ok(body)
            service.list_page(scope="marketplace", filter_by_user=True)

        params = get.call_args.kwargs["params"]
        assert params["scope"] == "marketplace"
        assert params["filter_by_user"] is True


def test_pagination_envelopes_share_one_model():
    assert IntegrationListPagination is ListPagination
    assert SkillPagination is ListPagination
