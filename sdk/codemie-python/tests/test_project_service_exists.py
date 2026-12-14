"""Unit tests for ProjectService.project_exists."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.services.project import ProjectService

_DETAIL = dict(
    name="p",
    project_type="shared",
    created_by="u",
    created_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    user_count=0,
    admin_count=0,
    members=[],
)


@pytest.fixture
def service():
    return ProjectService("https://api.example.com", "token")


def _response(status):
    response = MagicMock()
    response.status_code = status
    response.json.return_value = _DETAIL
    if status >= 400:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            response=response
        )
    return response


def test_project_exists_true_on_200(service):
    with patch("codemie_sdk.utils.http.requests.get", return_value=_response(200)):
        assert service.project_exists("p") is True


def test_project_exists_false_on_404(service):
    with patch("codemie_sdk.utils.http.requests.get", return_value=_response(404)):
        assert service.project_exists("p") is False


@pytest.mark.parametrize("status", [401, 500])
def test_project_exists_raises_on_other_http_errors(service, status):
    with patch("codemie_sdk.utils.http.requests.get", return_value=_response(status)):
        with pytest.raises(requests.exceptions.HTTPError):
            service.project_exists("p")


def test_project_exists_raises_on_connection_error(service):
    with patch(
        "codemie_sdk.utils.http.requests.get",
        side_effect=requests.exceptions.ConnectionError,
    ):
        with pytest.raises(requests.exceptions.ConnectionError):
            service.project_exists("p")


_NAMES = [
    ("a/b", "a%2Fb"),
    ("a?b", "a%3Fb"),
    ("a#b", "a%23b"),
    ("a b", "a%20b"),
]


def _called_url(call):
    return call.kwargs["url"]


@pytest.mark.parametrize(("name", "encoded"), _NAMES)
def test_get_project_detail_encodes_the_name_in_the_path(service, name, encoded):
    with patch(
        "codemie_sdk.utils.http.requests.get", return_value=_response(200)
    ) as get:
        service.get_project_detail(name)

    assert (
        _called_url(get.call_args) == f"https://api.example.com/v1/projects/{encoded}"
    )


@pytest.mark.parametrize(("name", "encoded"), _NAMES)
def test_project_exists_encodes_the_name_in_the_path(service, name, encoded):
    with patch(
        "codemie_sdk.utils.http.requests.get", return_value=_response(200)
    ) as get:
        assert service.project_exists(name) is True

    assert (
        _called_url(get.call_args) == f"https://api.example.com/v1/projects/{encoded}"
    )


def test_get_project_detail_sends_include_spending_only_when_true(service):
    with patch(
        "codemie_sdk.utils.http.requests.get", return_value=_response(200)
    ) as get:
        service.get_project_detail("p")
        service.get_project_detail("p", include_spending=False)
        service.get_project_detail("p", include_spending=True)

    absent, false, true = (c.kwargs.get("params") for c in get.call_args_list)
    assert not absent
    assert not false
    assert true == {"include_spending": True}


def test_get_project_detail_parses_spending_and_widget(service):
    payload = {
        **_DETAIL,
        "spending": {
            "current_spending": 4.0,
            "budget_reset_at": "2026-02-01T00:00:00Z",
            "time_until_reset": "3d",
            "budget_limit": 10.0,
            "total": 40.0,
            "spend_partial": True,
        },
        "spending_widget": {
            "data": {
                "columns": [{"id": "c", "label": "C", "type": "number"}],
                "rows": [
                    {
                        "budget_id": "b1",
                        "budget_category": "cli",
                        "current_spending": 1.0,
                        "spend_unavailable": True,
                    }
                ],
            }
        },
    }
    response = _response(200)
    response.json.return_value = payload
    with patch("codemie_sdk.utils.http.requests.get", return_value=response):
        detail = service.get_project_detail("p", include_spending=True)

    assert detail.spending.current_spending == 4.0
    assert detail.spending.total == 40.0
    assert detail.spending.spend_partial is True
    assert detail.spending_widget.data.columns[0].description is None
    row = detail.spending_widget.data.rows[0]
    assert row.is_assigned is None
    assert row.spend_unavailable is True
    assert row.spend_missing_amount is None


def test_get_project_detail_leaves_spending_none_when_omitted(service):
    with patch("codemie_sdk.utils.http.requests.get", return_value=_response(200)):
        detail = service.get_project_detail("p")

    assert detail.spending is None
    assert detail.spending_widget is None
