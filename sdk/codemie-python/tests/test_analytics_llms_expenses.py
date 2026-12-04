from unittest.mock import MagicMock, patch

from codemie_sdk.models.analytics import (
    PaginatedAnalyticsQueryParams,
    TabularResponse,
)
from codemie_sdk.services.analytics import AnalyticsService

_BODY = {
    "data": {
        "columns": [
            {"id": "model_name", "label": "Model", "type": "string"},
            {"id": "total_cost_usd", "label": "Total Cost (USD)", "type": "number"},
        ],
        "rows": [
            {"model_name": "model-a", "total_cost_usd": 2.5},
            {"model_name": "model-b", "total_cost_usd": None},
        ],
    },
    "metadata": {
        "timestamp": "2026-01-01T00:00:00Z",
        "data_as_of": "2026-01-01T00:00:00Z",
        "filters_applied": {},
        "execution_time_ms": 1.0,
    },
    "pagination": {"page": 0, "per_page": 10, "total_count": 2, "has_more": False},
}


def _ok_response(body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = body
    return response


def test_get_llms_expenses_passes_filters_and_parses_rows():
    service = AnalyticsService("https://api.example.com", "token")
    params = PaginatedAnalyticsQueryParams(
        time_period="last_7_days", client_source="cli", per_page=10
    )

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_BODY)
        result = service.get_llms_expenses(params)

    assert isinstance(result, TabularResponse)
    assert result.data.rows == [
        {"model_name": "model-a", "total_cost_usd": 2.5},
        {"model_name": "model-b", "total_cost_usd": None},
    ]
    assert [column.id for column in result.data.columns] == [
        "model_name",
        "total_cost_usd",
    ]
    assert result.pagination.total_count == 2
    kwargs = get.call_args.kwargs
    assert kwargs["url"] == "https://api.example.com/v1/analytics/llms-expenses"
    assert kwargs["params"] == {
        "time_period": "last_7_days",
        "client_source": "cli",
        "page": 0,
        "per_page": 10,
    }


def test_get_llms_expenses_without_params_sends_no_query():
    service = AnalyticsService("https://api.example.com", "token")

    with patch("codemie_sdk.utils.http.requests.get") as get:
        get.return_value = _ok_response(_BODY)
        service.get_llms_expenses()

    assert get.call_args.kwargs["params"] == {}
