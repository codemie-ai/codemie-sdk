from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from codemie_sdk.models.analytics import (
    CliEnrichedUserQueryParams,
    CliInsightsUserDetailQueryParams,
    MetricResponse,
    PaginatedAnalyticsQueryParams,
    SummariesResponse,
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

_SUMMARY_BODY = {
    "data": {
        "metrics": [
            {
                "id": "total_cost",
                "label": "Total Cost",
                "type": "number",
                "value": 1.5,
                "format": "currency",
                "spend_unavailable": False,
            }
        ]
    },
    "metadata": _METADATA,
}

TABLE_ENDPOINTS = [
    pytest.param("get_cli_tools", "/v1/analytics/cli-tools", id="cli_tools"),
    pytest.param(
        "get_cli_insights_weekday_pattern",
        "/v1/analytics/cli-insights-weekday-pattern",
        id="weekday_pattern",
    ),
    pytest.param(
        "get_cli_insights_hourly_usage",
        "/v1/analytics/cli-insights-hourly-usage",
        id="hourly_usage",
    ),
    pytest.param(
        "get_cli_insights_session_depth",
        "/v1/analytics/cli-insights-session-depth",
        id="session_depth",
    ),
    pytest.param(
        "get_cli_insights_top_users_by_cost",
        "/v1/analytics/cli-insights-top-users-by-cost",
        id="top_users_by_cost",
    ),
    pytest.param(
        "get_cli_insights_top_projects_by_cost",
        "/v1/analytics/cli-insights-top-projects-by-cost",
        id="top_projects_by_cost",
    ),
    pytest.param(
        "get_cli_insights_top_spenders",
        "/v1/analytics/cli-insights-top-spenders",
        id="top_spenders",
    ),
    pytest.param(
        "get_cli_insights_users", "/v1/analytics/cli-insights-users", id="all_users"
    ),
]

ENRICHED_ENDPOINTS = [
    pytest.param(
        "get_cli_insights_by_enriched_user_country",
        "/v1/analytics/cli-insights-by-enriched-user-country",
        id="country",
    ),
    pytest.param(
        "get_cli_insights_by_enriched_user_city",
        "/v1/analytics/cli-insights-by-enriched-user-city",
        id="city",
    ),
    pytest.param(
        "get_cli_insights_by_enriched_user_job_title",
        "/v1/analytics/cli-insights-by-enriched-user-job-title",
        id="job_title",
    ),
    pytest.param(
        "get_cli_insights_by_enriched_user_primary_skill",
        "/v1/analytics/cli-insights-by-enriched-user-primary-skill",
        id="primary_skill",
    ),
    pytest.param(
        "get_cli_insights_by_enriched_user_job_title_group",
        "/v1/analytics/cli-insights-by-enriched-user-job-title-group",
        id="job_title_group",
    ),
]

USER_DRILLDOWNS = [
    pytest.param(
        "get_cli_insights_user_key_metrics",
        "/v1/analytics/cli-insights-user-key-metrics",
        _SUMMARY_BODY,
        SummariesResponse,
        id="key_metrics",
    ),
    pytest.param(
        "get_cli_insights_user_workflow_intent",
        "/v1/analytics/cli-insights-user-workflow-intent",
        _SUMMARY_BODY,
        SummariesResponse,
        id="workflow_intent",
    ),
    pytest.param(
        "get_cli_insights_user_tools",
        "/v1/analytics/cli-insights-user-tools",
        _TABULAR_BODY,
        TabularResponse,
        id="tools",
    ),
    pytest.param(
        "get_cli_insights_user_models",
        "/v1/analytics/cli-insights-user-models",
        _TABULAR_BODY,
        TabularResponse,
        id="models",
    ),
    pytest.param(
        "get_cli_insights_user_repositories",
        "/v1/analytics/cli-insights-user-repositories",
        _TABULAR_BODY,
        TabularResponse,
        id="repositories",
    ),
]


def _ok_response(body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = body
    return response


@pytest.mark.parametrize("method, path", TABLE_ENDPOINTS)
def test_table_endpoint_passes_filters_and_parses_rows(method, path):
    service = AnalyticsService(_API, "token")
    params = PaginatedAnalyticsQueryParams(
        time_period="last_hour", users="user-1", projects="project-1", per_page=5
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
        "page": 0,
        "per_page": 5,
    }


@pytest.mark.parametrize("method, path", TABLE_ENDPOINTS)
def test_table_endpoint_without_params_sends_no_query(method, path):
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        getattr(service, method)()

    assert get.call_args.kwargs["url"] == f"{_API}{path}"
    assert get.call_args.kwargs["params"] == {}


@pytest.mark.parametrize("method, path", ENRICHED_ENDPOINTS)
def test_enriched_user_endpoint_passes_paging_and_top_n(method, path):
    service = AnalyticsService(_API, "token")
    params = CliEnrichedUserQueryParams(projects="project-1", per_page=10, top_n=3)

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        result = getattr(service, method)(params)

    assert isinstance(result, TabularResponse)
    kwargs = get.call_args.kwargs
    assert kwargs["url"] == f"{_API}{path}"
    assert kwargs["params"] == {
        "projects": "project-1",
        "per_page": 10,
        "top_n": 3,
    }


@pytest.mark.parametrize("method, path", ENRICHED_ENDPOINTS)
def test_enriched_user_endpoint_sends_no_paging_unless_it_is_set(method, path):
    service = AnalyticsService(_API, "token")
    params = CliEnrichedUserQueryParams(projects="project-1")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        getattr(service, method)(params)

    assert get.call_args.kwargs["params"] == {"projects": "project-1"}


def test_enriched_user_params_keep_the_backend_page_size_limits():
    with pytest.raises(ValidationError):
        CliEnrichedUserQueryParams(per_page=1001)
    with pytest.raises(ValidationError):
        CliEnrichedUserQueryParams(per_page=0)
    with pytest.raises(ValidationError):
        CliEnrichedUserQueryParams(page=-1)
    assert CliEnrichedUserQueryParams(per_page=1000, page=0).per_page == 1000


@pytest.mark.parametrize("method, path", ENRICHED_ENDPOINTS)
def test_enriched_user_endpoint_without_params_sends_no_query(method, path):
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_TABULAR_BODY)
        getattr(service, method)()

    assert get.call_args.kwargs["url"] == f"{_API}{path}"
    assert get.call_args.kwargs["params"] == {}


@pytest.mark.parametrize("method, path, body, model", USER_DRILLDOWNS)
def test_user_drilldown_sends_the_user_and_parses_the_payload(
    method, path, body, model
):
    service = AnalyticsService(_API, "token")
    params = CliInsightsUserDetailQueryParams(
        user_name="jane@example.com", user_id="u-1", time_period="last_7_days"
    )

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        result = getattr(service, method)(params)

    assert isinstance(result, model)
    kwargs = get.call_args.kwargs
    assert kwargs["url"] == f"{_API}{path}"
    assert kwargs["params"] == {
        "user_name": "jane@example.com",
        "user_id": "u-1",
        "time_period": "last_7_days",
    }


@pytest.mark.parametrize("method, path, body, model", USER_DRILLDOWNS)
def test_user_drilldown_omits_an_unset_user_id(method, path, body, model):
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        getattr(service, method)(
            CliInsightsUserDetailQueryParams(user_name="jane@example.com")
        )

    assert get.call_args.kwargs["params"] == {"user_name": "jane@example.com"}


def test_user_drilldown_params_require_a_user_name():
    with pytest.raises(ValidationError):
        CliInsightsUserDetailQueryParams(user_name="  ")


def test_key_metrics_keep_the_metric_values():
    service = AnalyticsService(_API, "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_SUMMARY_BODY)
        result = service.get_cli_insights_user_key_metrics(
            CliInsightsUserDetailQueryParams(user_name="jane@example.com")
        )

    assert [(m.id, m.value) for m in result.data.metrics] == [("total_cost", 1.5)]


def test_send_metric_posts_the_name_attributes_and_headers():
    service = AnalyticsService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response(
            {"success": True, "message": "Metric 'm' sent successfully"}
        )
        result = service.send_metric(
            "codemie_cli_session_total",
            {"session_id": "s-1"},
            headers={"X-CodeMie-Client": "codemie-claude"},
        )

    assert isinstance(result, MetricResponse)
    assert result.success is True
    kwargs = post.call_args.kwargs
    assert kwargs["url"] == f"{_API}/v1/metrics"
    assert kwargs["json"] == {
        "name": "codemie_cli_session_total",
        "attributes": {"session_id": "s-1"},
    }
    assert kwargs["headers"]["X-CodeMie-Client"] == "codemie-claude"
    assert kwargs["headers"]["Authorization"] == "Bearer token"


def test_send_metric_without_attributes_sends_an_empty_object():
    service = AnalyticsService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response({"success": True, "message": "ok"})
        service.send_metric("some_metric")

    assert post.call_args.kwargs["json"] == {"name": "some_metric", "attributes": {}}


@pytest.mark.parametrize("name", ["Authorization", "authorization", "X-Other", "Host"])
def test_send_metric_refuses_headers_that_are_not_telemetry(name):
    service = AnalyticsService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.post") as post:
        with pytest.raises(ValueError, match="telemetry headers"):
            service.send_metric(
                "some_metric", headers={"X-CodeMie-Client": "x", name: "Bearer other"}
            )

    post.assert_not_called()


def test_send_metric_keeps_the_client_credentials_and_matches_names_in_any_case():
    service = AnalyticsService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.post") as post:
        post.return_value = _ok_response({"success": True, "message": "ok"})
        service.send_metric(
            "some_metric",
            headers={"x-codemie-client": "codemie-claude", "X-CODEMIE-PROJECT": "p"},
        )

    headers = post.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer token"
    assert headers["x-codemie-client"] == "codemie-claude"
    assert headers["X-CODEMIE-PROJECT"] == "p"
