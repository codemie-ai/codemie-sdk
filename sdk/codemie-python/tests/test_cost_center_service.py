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

"""Unit tests for the cost center project-budgets list: route, verb and parsing."""

from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
import requests

from codemie_sdk.models.cost_center import LinkedProjectBudgetSummary
from codemie_sdk.services.cost_center import CostCenterService


def _response(payload, status: int = 200) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.content = b"[]"
    response.json.return_value = payload
    if status >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(
            f"{status} error", response=response
        )
    return response


def _budget(category: str, duration: str, **overrides) -> dict:
    item = {
        "budget_category": category,
        "budget_duration": duration,
        "soft_budget": 5.0,
        "max_budget": 10.0,
        "member_count": 1,
        "allocated_member_budget_total": 10.0,
        "current_spending": 0.0,
    }
    item.update(overrides)
    return item


@pytest.fixture
def service() -> CostCenterService:
    return CostCenterService("https://api.example.com", "token")


def test_get_project_budgets_requests_the_project_budgets_route(service):
    cost_center_id = uuid4()
    with patch(
        "codemie_sdk.utils.http.requests.get", return_value=_response([])
    ) as get:
        result = service.get_project_budgets(cost_center_id)

    assert get.call_args.kwargs["url"] == (
        f"https://api.example.com/v1/admin/cost-centers/{cost_center_id}/project-budgets"
    )
    assert result == []


def test_get_project_budgets_parses_each_project_with_its_own_period(service):
    payload = [
        {
            "project_name": "alpha",
            "budget_state": "assigned",
            "current_spending": 1.5,
            "budget_limit": 10.0,
            "total_percent": 15.0,
            "budgets": [_budget("platform", "30d"), _budget("cli", "30d")],
        },
        {
            "project_name": "beta",
            "budget_state": "assigned",
            "budgets": [_budget("platform", "7d")],
        },
        {"project_name": "gamma", "budget_state": "unassigned", "budgets": []},
    ]
    with patch("codemie_sdk.utils.http.requests.get", return_value=_response(payload)):
        result = service.get_project_budgets(uuid4())

    assert all(isinstance(item, LinkedProjectBudgetSummary) for item in result)
    assert [item.project_name for item in result] == ["alpha", "beta", "gamma"]
    assert [item.budget_state for item in result] == [
        "assigned",
        "assigned",
        "unassigned",
    ]
    assert [b.budget_duration for b in result[0].budgets] == ["30d", "30d"]
    assert [b.budget_duration for b in result[1].budgets] == ["7d"]
    assert result[2].budgets == []
    assert result[0].current_spending == 1.5
    assert result[1].current_spending is None
    assert result[1].spend_unavailable is False


def test_get_project_budgets_returns_empty_list_for_an_empty_body(service):
    response = _response(None, 204)
    response.content = b""
    with patch("codemie_sdk.utils.http.requests.get", return_value=response):
        result = service.get_project_budgets(uuid4())

    assert result == []


@pytest.mark.parametrize("status", [403, 404])
def test_get_project_budgets_raises_http_error_carrying_the_response(service, status):
    with patch(
        "codemie_sdk.utils.http.requests.get",
        return_value=_response({}, status),
    ):
        with pytest.raises(requests.HTTPError) as exc_info:
            service.get_project_budgets(uuid4())

    assert exc_info.value.response.status_code == status
