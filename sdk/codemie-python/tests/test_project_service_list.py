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

"""Unit tests for the query ProjectService.list_projects sends."""

from unittest.mock import MagicMock, patch
from uuid import UUID

import pytest
import requests

from codemie_sdk.models.project_budget import ProjectBudgetError
from codemie_sdk.services.project import ProjectService

_FIRST = UUID("5f0c3a52-8d51-4b7b-9a53-2f7a6d1f2c11")
_SECOND = UUID("0b6f1c2e-3d4a-4f5b-8c6d-7e8f9a0b1c2d")
_EMPTY_PAGE = {"data": [], "pagination": {"total": 0, "page": 0, "per_page": 20}}


@pytest.fixture
def service():
    return ProjectService("https://api.example.com", "token")


def _list(service, **kwargs) -> dict:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = _EMPTY_PAGE
    with patch("codemie_sdk.utils.http.requests.get", return_value=response) as get:
        service.list_projects(**kwargs)
    return get.call_args.kwargs["params"]


def test_cost_center_ids_are_sent_as_a_list_of_strings(service):
    params = _list(service, cost_center_ids=[_FIRST, _SECOND])

    assert params["cost_center_ids"] == [str(_FIRST), str(_SECOND)]


def test_cost_center_ids_are_kept_next_to_search_and_sort(service):
    params = _list(
        service,
        search="alpha",
        sort_by="name",
        sort_order="desc",
        cost_center_ids=[_FIRST],
    )

    assert params["cost_center_ids"] == [str(_FIRST)]
    assert params["search"] == "alpha"
    assert params["sort_by"] == "name"
    assert params["sort_order"] == "desc"


def test_cost_center_ids_accept_uuid_strings(service):
    params = _list(service, cost_center_ids=[str(_FIRST)])

    assert params["cost_center_ids"] == [str(_FIRST)]


def test_invalid_cost_center_id_fails_before_the_request(service):
    with patch("codemie_sdk.utils.http.requests.get") as get:
        with pytest.raises(
            ValueError, match="cost_center_ids contains an invalid UUID"
        ):
            service.list_projects(cost_center_ids=[_FIRST, "not-a-uuid"])

    get.assert_not_called()


@pytest.mark.parametrize("single", [_FIRST, str(_FIRST)], ids=["uuid", "str"])
def test_single_cost_center_id_is_rejected_with_a_clear_error(service, single):
    with patch("codemie_sdk.utils.http.requests.get") as get:
        with pytest.raises(TypeError, match="cost_center_ids must be a list"):
            service.list_projects(cost_center_ids=single)

    get.assert_not_called()


@pytest.mark.parametrize("empty", [None, []], ids=["none", "empty list"])
def test_cost_center_ids_are_omitted_when_empty(service, empty):
    params = _list(service, cost_center_ids=empty)

    assert "cost_center_ids" not in params


def test_budget_category_is_sent_next_to_the_other_filters(service):
    params = _list(
        service,
        search="alpha",
        include_budgets=True,
        budget_category="platform",
    )

    assert params["budget_category"] == "platform"
    assert params["search"] == "alpha"
    assert params["include_budgets"] is True


@pytest.mark.parametrize("empty", [None, ""], ids=["none", "empty string"])
def test_budget_category_is_omitted_when_empty(service, empty):
    params = _list(service, budget_category=empty)

    assert "budget_category" not in params


@pytest.mark.parametrize("empty", [None, ""], ids=["none", "empty string"])
def test_an_empty_budget_category_is_no_filter_so_the_enforcement_400_propagates(
    service, empty
):
    response = MagicMock()
    response.status_code = 400
    response.content = b"{}"
    response.json.return_value = {
        "error": {
            "message": "Project budget filtering requires budget enforcement provider configuration",
            "details": None,
            "help": None,
        }
    }
    response.text = "{}"
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "400 error", response=response
    )
    with patch("codemie_sdk.utils.http.requests.get", return_value=response):
        with pytest.raises(requests.exceptions.HTTPError) as caught:
            service.list_projects(budget_category=empty)

    assert not isinstance(caught.value, ProjectBudgetError)


def test_include_spending_is_sent_only_when_true(service):
    assert "include_spending" not in _list(service)
    assert "include_spending" not in _list(service, include_spending=False)
    assert _list(service, include_spending=True)["include_spending"] is True


def _list_page(service, page):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = page
    with patch("codemie_sdk.utils.http.requests.get", return_value=response):
        return service.list_projects(include_spending=True)


def _row(**extra):
    return {
        "name": "p",
        "project_type": "shared",
        "user_count": 1,
        "admin_count": 1,
        **extra,
    }


def _page(*rows):
    return {
        "data": list(rows),
        "pagination": {"total": len(rows), "page": 0, "per_page": 20},
    }


def test_list_parses_the_spending_summary_with_its_flags(service):
    row = _row(
        spending={
            "current_spending": 12.5,
            "budget_limit": 50.0,
            "total_percent": 25.0,
            "spend_unavailable": False,
            "spend_partial": True,
            "spend_missing_amount": 3.0,
        }
    )

    item = _list_page(service, _page(row)).data[0]

    assert item.spending.current_spending == 12.5
    assert item.spending.budget_limit == 50.0
    assert item.spending.total_percent == 25.0
    assert item.spending.spend_partial is True
    assert item.spending.spend_unavailable is False
    assert item.spending.spend_missing_amount == 3.0


def test_list_keeps_absent_sections_as_none(service):
    item = _list_page(service, _page(_row())).data[0]

    assert item.spending is None
    assert item.budgets is None


def test_list_keeps_an_empty_budgets_list_distinct_from_absent(service):
    item = _list_page(service, _page(_row(budgets=[]))).data[0]

    assert item.budgets == []


def test_list_parses_budget_spend_flags(service):
    budget = {
        "budget_id": "b1",
        "name": "n",
        "budget_category": "platform",
        "soft_budget": 1.0,
        "max_budget": 2.0,
        "budget_duration": "30d",
        "member_count": 1,
        "allocated_member_budget_total": 0.0,
        "current_spending": 0.5,
        "spend_partial": True,
        "spend_missing_amount": 1.5,
    }

    item = _list_page(service, _page(_row(budgets=[budget]))).data[0]

    assert item.budgets[0].current_spending == 0.5
    assert item.budgets[0].spend_partial is True
    assert item.budgets[0].spend_unavailable is None
    assert item.budgets[0].spend_missing_amount == 1.5
