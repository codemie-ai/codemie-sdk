from unittest.mock import MagicMock, patch

from codemie_sdk.models.analytics import HostedUsageAppResponse, HostedUsageQueryParams
from codemie_sdk.models.hosted_application import HostedApplication
from codemie_sdk.services.analytics import AnalyticsService

_APP_ID = "11111111-1111-4111-8111-111111111111"
_METADATA = {
    "timestamp": "2026-12-01T00:00:00Z",
    "data_as_of": "2026-12-01T00:00:00Z",
    "filters_applied": {},
    "execution_time_ms": 1.0,
}


def _ok_response(body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.content = b"{}"
    response.json.return_value = body
    return response


def test_get_hosted_application_usage_sends_the_view_and_parses_the_answer():
    service = AnalyticsService("https://api.example.com", "token")
    body = {
        "app_id": _APP_ID,
        "view": "weekly_6m",
        "interval": "week",
        "period_start": "2026-06-01T00:00:00+00:00",
        "period_end": "2026-12-01T00:00:00+00:00",
        "period_available": True,
        "opens": 3,
        "unique_users": 2,
        "buckets": [{"start": "2026-11-30", "opens": 3, "unique_users": 2}],
        "all_time_unique_users": 2,
        "last_opened_at": "2026-12-01T10:00:00+00:00",
        "extra_key": "kept",
    }

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        result = service.get_hosted_application_usage(_APP_ID, "weekly_6m")

    kwargs = get.call_args.kwargs
    assert kwargs["url"] == (
        f"https://api.example.com/v1/analytics/hosted-applications/{_APP_ID}/usage"
    )
    assert kwargs["params"] == {"view": "weekly_6m"}
    assert result.opens == 3
    assert result.unique_users == 2
    assert result.buckets[0].start == "2026-11-30"
    assert result.model_dump()["extra_key"] == "kept"


def test_get_hosted_application_usage_defaults_to_the_daily_view():
    service = AnalyticsService("https://api.example.com", "token")
    body = {
        "app_id": _APP_ID,
        "view": "daily_30d",
        "interval": "day",
        "period_start": "2026-11-03T00:00:00+00:00",
        "period_end": "2026-12-01T00:00:00+00:00",
        "buckets": [],
        "all_time_unique_users": 0,
    }

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        result = service.get_hosted_application_usage(_APP_ID)

    assert get.call_args.kwargs["params"] == {"view": "daily_30d"}
    assert result.opens is None
    assert result.last_opened_at is None


def test_get_hosted_applications_usage_sends_sort_and_keeps_every_column():
    service = AnalyticsService("https://api.example.com", "token")
    body = {
        "data": {
            "columns": [{"id": "app_id", "label": "Application ID", "type": "string"}],
            "rows": [{"app_id": _APP_ID, "opens": 3, "unique_users": 2}],
        },
        "metadata": _METADATA,
        "pagination": {"page": 0, "per_page": 20, "total_count": 1, "has_more": False},
    }

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        result = service.get_hosted_applications_usage(
            HostedUsageQueryParams(sort="unique_users", per_page=50)
        )

    kwargs = get.call_args.kwargs
    assert kwargs["url"] == (
        "https://api.example.com/v1/analytics/hosted-applications/usage"
    )
    assert kwargs["params"] == {"sort": "unique_users", "page": 0, "per_page": 50}
    assert result.data.rows == [{"app_id": _APP_ID, "opens": 3, "unique_users": 2}]
    assert result.pagination.total_count == 1


def test_hosted_application_reads_unique_users_count():
    app = {"id": _APP_ID, "name": "demo", "unique_users_count": 2}

    assert HostedApplication.model_validate(app).unique_users_count == 2
    assert (
        HostedApplication.model_validate(
            {"id": _APP_ID, "name": "demo"}
        ).unique_users_count
        is None
    )


def test_hosted_usage_query_params_expose_only_the_route_filters():
    assert "assistant_id" not in HostedUsageQueryParams.model_fields
    assert "client_source" not in HostedUsageQueryParams.model_fields
    assert set(
        HostedUsageQueryParams(time_period="last_7_days", users="a@b.c").model_dump(
            exclude_none=True
        )
    ) == {"time_period", "users", "page", "per_page"}


def test_get_hosted_application_usage_encodes_the_app_id_in_the_path():
    service = AnalyticsService("https://api.example.com", "token")
    body = {
        "app_id": "a/b?view=weekly_6m",
        "view": "weekly_6m",
        "interval": "week",
        "period_start": "2026-06-01T00:00:00+00:00",
        "period_end": "2026-12-01T00:00:00+00:00",
        "buckets": [],
        "all_time_unique_users": 0,
    }

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(body)
        service.get_hosted_application_usage("a/b?view=weekly_6m", "weekly_6m")

    kwargs = get.call_args.kwargs
    assert kwargs["url"] == (
        "https://api.example.com/v1/analytics/hosted-applications/"
        "a%2Fb%3Fview%3Dweekly_6m/usage"
    )
    assert kwargs["params"] == {"view": "weekly_6m"}


def test_hosted_usage_app_response_accepts_a_view_and_interval_added_later():
    parsed = HostedUsageAppResponse.model_validate(
        {
            "app_id": _APP_ID,
            "view": "monthly_12m",
            "interval": "month",
            "period_start": "2026-01-01T00:00:00+00:00",
            "period_end": "2026-12-01T00:00:00+00:00",
            "all_time_unique_users": 0,
        }
    )

    assert parsed.view == "monthly_12m"
    assert parsed.interval == "month"


def test_hosted_usage_models_are_exported_from_the_package_root():
    from codemie_sdk import HostedUsageAppResponse as Root, HostedUsageQueryParams as P

    assert Root is HostedUsageAppResponse
    assert P is HostedUsageQueryParams
