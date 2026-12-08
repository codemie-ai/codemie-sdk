from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.models.analytics import (
    AnalyticsQueryParams,
    PaginatedAnalyticsQueryParams,
    TabularResponse,
)
from codemie_sdk.services.analytics import AnalyticsService

_API = "https://api.example.com"

_METADATA = {
    "timestamp": "2026-01-01T00:00:00Z",
    "data_as_of": "2026-01-01T00:00:00Z",
    "filters_applied": {},
    "execution_time_ms": 1.0,
}

_TABULAR_BODY = {
    "data": {
        "columns": [{"id": "name", "label": "Name", "type": "string"}],
        "rows": [{"name": "row-1"}],
    },
    "metadata": _METADATA,
    "pagination": {"page": 0, "per_page": 20, "total_count": 1, "has_more": False},
}

PAGINATED_TABLE_ENDPOINTS = [
    pytest.param(
        "get_platform_spending_by_users",
        "/v1/analytics/spending/by-users/platform",
        id="platform_spending_by_users",
    ),
    pytest.param(
        "get_cli_spending_by_users",
        "/v1/analytics/spending/by-users/cli",
        id="cli_spending_by_users",
    ),
    pytest.param("get_power_users", "/v1/analytics/power-users", id="power_users"),
    pytest.param(
        "get_top_agents_usage", "/v1/analytics/top-agents-usage", id="top_agents_usage"
    ),
    pytest.param(
        "get_top_workflow_usage",
        "/v1/analytics/top-workflow-usage",
        id="top_workflow_usage",
    ),
    pytest.param(
        "get_published_to_marketplace",
        "/v1/analytics/published-to-marketplace",
        id="published_to_marketplace",
    ),
    pytest.param(
        "get_routing_requested_model_distribution",
        "/v1/analytics/routing/requested-model-distribution",
        id="routing_requested_model_distribution",
    ),
    pytest.param(
        "get_routing_paths", "/v1/analytics/routing/paths", id="routing_paths"
    ),
]

UNPAGINATED_TABLE_ENDPOINTS = [
    pytest.param(
        "get_routing_activity", "/v1/analytics/routing/activity", id="routing_activity"
    ),
]


def _ok_response(body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = body
    return response


@pytest.mark.parametrize("method, path", PAGINATED_TABLE_ENDPOINTS)
def test_paginated_table_endpoint_passes_filters_and_parses_rows(method, path):
    service = AnalyticsService(_API, "token")
    params = PaginatedAnalyticsQueryParams(
        time_period="last_hour", users="user-1", projects="project-1", per_page=5
    )

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        result = getattr(service, method)(params)

    assert isinstance(result, TabularResponse)
    assert result.data.rows == [{"name": "row-1"}]
    assert result.pagination.total_count == 1
    kwargs = get.call_args.kwargs
    assert kwargs["url"] == f"{_API}{path}"
    assert kwargs["params"] == {
        "time_period": "last_hour",
        "users": "user-1",
        "projects": "project-1",
        "page": 0,
        "per_page": 5,
    }


@pytest.mark.parametrize("method, path", PAGINATED_TABLE_ENDPOINTS)
def test_paginated_table_endpoint_without_params_sends_no_query(method, path):
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        getattr(service, method)()

    assert get.call_args.kwargs["url"] == f"{_API}{path}"
    assert get.call_args.kwargs["params"] == {}


@pytest.mark.parametrize("method, path", UNPAGINATED_TABLE_ENDPOINTS)
def test_unpaginated_table_endpoint_passes_filters_without_paging(method, path):
    service = AnalyticsService(_API, "token")
    params = AnalyticsQueryParams(
        time_period="last_hour", users="user-1", projects="project-1"
    )

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        result = getattr(service, method)(params)

    assert isinstance(result, TabularResponse)
    assert result.data.rows == [{"name": "row-1"}]
    kwargs = get.call_args.kwargs
    assert kwargs["url"] == f"{_API}{path}"
    assert kwargs["params"] == {
        "time_period": "last_hour",
        "users": "user-1",
        "projects": "project-1",
    }


@pytest.mark.parametrize("method, path", UNPAGINATED_TABLE_ENDPOINTS)
def test_unpaginated_table_endpoint_without_params_sends_no_query(method, path):
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        getattr(service, method)()

    assert get.call_args.kwargs["url"] == f"{_API}{path}"
    assert get.call_args.kwargs["params"] == {}


def test_get_project_member_spending_sends_the_project_with_filters_and_paging():
    service = AnalyticsService(_API, "token")
    params = PaginatedAnalyticsQueryParams(
        time_period="last_hour", projects="other-project", per_page=5
    )

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        result = service.get_project_member_spending("project-1", params)

    assert isinstance(result, TabularResponse)
    assert result.data.rows == [{"name": "row-1"}]
    kwargs = get.call_args.kwargs
    assert kwargs["url"] == f"{_API}/v1/analytics/project-member-spending"
    assert kwargs["params"] == {
        "time_period": "last_hour",
        "projects": "project-1",
        "page": 0,
        "per_page": 5,
    }


def test_get_project_member_spending_sends_only_the_project_without_params():
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        service.get_project_member_spending(" project-1 ")

    assert get.call_args.kwargs["params"] == {"projects": "project-1"}


@pytest.mark.parametrize("project", ["", "  ", "project-1,project-2", None])
def test_get_project_member_spending_rejects_a_missing_or_ambiguous_project(project):
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        with pytest.raises(ValueError):
            service.get_project_member_spending(project)

    get.assert_not_called()
