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

"""Unit tests for the project budgets service: reset route, verb and error propagation."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.services.project_budgets import ProjectBudgetsService

_BASE = "https://api.example.com/v1/admin/project-budgets"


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
def service() -> ProjectBudgetsService:
    return ProjectBudgetsService("https://api.example.com", "token")


def test_reset_posts_to_the_budget_reset_route_and_returns_the_budget(service):
    budget = {"budget_id": "budget-1", "budget_reset_at": "2026-01-01T00:00:00Z"}
    with patch(
        "codemie_sdk.utils.http.requests.post", return_value=_response(budget)
    ) as post:
        result = service.reset("budget-1")

    assert post.call_args.kwargs["url"] == f"{_BASE}/budget-1/reset"
    assert post.call_args.kwargs["json"] is None
    assert result == budget


def test_reset_does_not_unwrap_the_response_data_field(service):
    budget = {"budget_id": "budget-1", "data": "a field of the budget"}
    with patch("codemie_sdk.utils.http.requests.post", return_value=_response(budget)):
        result = service.reset("budget-1")

    assert result == budget


@pytest.mark.parametrize("status", [403, 404, 502])
def test_reset_raises_http_error_carrying_the_response(service, status):
    with patch(
        "codemie_sdk.utils.http.requests.post",
        return_value=_response({"error": {"message": "refused"}}, status),
    ):
        with pytest.raises(requests.HTTPError) as exc_info:
            service.reset("budget-1")

    assert exc_info.value.response.status_code == status


def test_reset_rejects_an_empty_budget_id(service):
    with pytest.raises(ValueError):
        service.reset("")
