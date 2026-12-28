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

"""Unit tests for the project budget groups service: reset route, verb and error propagation."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.services.project_budget_groups import ProjectBudgetGroupsService

_BASE = "https://api.example.com/v1/admin/project-budget-groups"


def _response(payload, status: int = 200) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.content = b"{}"
    response.json.return_value = payload
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(
            f"{status} error", response=response
        )
    return response


@pytest.fixture
def service() -> ProjectBudgetGroupsService:
    return ProjectBudgetGroupsService("https://api.example.com", "token")


def test_reset_posts_to_the_group_reset_route_and_returns_the_group(service):
    group = {"group_id": "group-1", "categories": [{"category": "platform"}]}
    with patch(
        "codemie_sdk.utils.http.requests.post", return_value=_response(group)
    ) as post:
        result = service.reset("group-1")

    assert post.call_args.kwargs["url"] == f"{_BASE}/group-1/reset"
    assert post.call_args.kwargs["json"] is None
    assert result == group


@pytest.mark.parametrize("status", [403, 404, 502])
def test_reset_raises_http_error_carrying_the_response(service, status):
    with patch(
        "codemie_sdk.utils.http.requests.post",
        return_value=_response({"error": {"message": "refused"}}, status),
    ):
        with pytest.raises(requests.HTTPError) as exc_info:
            service.reset("group-1")

    assert exc_info.value.response.status_code == status


def test_reset_rejects_an_empty_group_id(service):
    with pytest.raises(ValueError):
        service.reset("")
