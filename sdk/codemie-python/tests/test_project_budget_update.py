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

"""Group update: a total, categories or both, with the checks that run before any HTTP call."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.project_budget import ProjectBudgetError
from codemie_sdk.services.project_budget_groups import ProjectBudgetGroupsService

_API = "https://api.example.com"
_PUT = "codemie_sdk.utils.http.requests.put"
_GET = "codemie_sdk.utils.http.requests.get"
_POST = "codemie_sdk.utils.http.requests.post"
_PATCH = "codemie_sdk.utils.http.requests.patch"
_DELETE = "codemie_sdk.utils.http.requests.delete"


@pytest.fixture
def service() -> ProjectBudgetGroupsService:
    return ProjectBudgetGroupsService(_API, "token")


def _ok(body: dict | None = None) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.content = b"{}"
    response.json.return_value = body if body is not None else {"group_id": "g-1"}
    return response


def test_total_only_update_sends_one_put_with_just_the_total(service):
    answer = {"group_id": "g-1", "total_amount": 2500}
    with (
        patch(_PUT, return_value=_ok(answer)) as put,
        patch(_GET) as get,
        patch(_POST) as post,
        patch(_PATCH) as patch_request,
        patch(_DELETE) as delete,
    ):
        result = service.update("g-1", total_amount=2500)
    assert put.call_count == 1
    assert put.call_args.kwargs["json"] == {"total_amount": 2500}
    assert put.call_args.kwargs["url"].endswith("/v1/admin/project-budget-groups/g-1")
    assert result == answer
    assert get.call_count == post.call_count == 0
    assert patch_request.call_count == delete.call_count == 0


def test_update_with_both_fields_sends_the_total_and_the_percentages(service):
    with patch(_PUT, return_value=_ok()) as put:
        service.update("g-1", {"cli": 30, "platform": 70}, total_amount=1000)
    assert put.call_args.kwargs["json"] == {
        "categories": {"cli": {"pct": 30}, "platform": {"pct": 70}},
        "total_amount": 1000,
    }


def test_update_quotes_the_group_id_in_the_path(service):
    with patch(_PUT, return_value=_ok()) as put:
        service.update("a b/c", total_amount=10)
    assert put.call_args.kwargs["url"].endswith(
        "/v1/admin/project-budget-groups/a%20b%2Fc"
    )


def test_empty_categories_with_a_total_is_invalid_request_before_any_call(service):
    with patch(_PUT) as put:
        with pytest.raises(ProjectBudgetError) as raised:
            service.update("g-1", {}, total_amount=100)
    assert raised.value.kind == "invalid_request"
    assert not put.called


def test_update_without_any_field_is_a_value_error_before_any_call(service):
    with patch(_PUT) as put:
        with pytest.raises(ValueError):
            service.update("g-1")
    assert not put.called


@pytest.mark.parametrize(
    "total", [float("nan"), float("inf"), float("-inf"), "100", True]
)
def test_a_total_that_is_not_a_finite_number_is_invalid_request_before_any_call(
    service, total
):
    with patch(_PUT) as put:
        with pytest.raises(ProjectBudgetError) as raised:
            service.update("g-1", total_amount=total)
    assert raised.value.kind == "invalid_request"
    assert not put.called


def test_an_int_too_large_for_a_float_is_invalid_request_before_any_call(service):
    with patch(_PUT) as put:
        with pytest.raises(ProjectBudgetError) as raised:
            service.update("g-1", total_amount=10**400)
    assert raised.value.kind == "invalid_request"
    assert not put.called


@pytest.mark.parametrize("total", [0, -5])
def test_a_zero_or_negative_total_reaches_the_body_unchanged(service, total):
    with patch(_PUT, return_value=_ok()) as put:
        service.update("g-1", total_amount=total)
    assert put.call_args.kwargs["json"] == {"total_amount": total}


def _failed(status: int, message: str | None = None) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.content = b"{}"
    body = {"error": {"message": message}} if message else None
    response.json.return_value = body
    response.text = message or ""
    if body is None:
        response.json.side_effect = ValueError("not JSON")
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        f"{status} error", response=response
    )
    return response


def test_a_400_on_update_is_invalid_request_with_the_platform_reason(service):
    with patch(_PUT, return_value=_failed(400, "total below the sum of spent amounts")):
        with pytest.raises(ProjectBudgetError) as raised:
            service.update("g-1", total_amount=10)
    error = raised.value
    assert error.kind == "invalid_request"
    assert error.status == 400
    assert error.reason == "total below the sum of spent amounts"
    assert error.project is None
    assert isinstance(error.__cause__, requests.exceptions.HTTPError)


def test_a_403_with_the_budget_off_reason_on_update_is_unavailable(service):
    reason = "Feature not available: budget management is disabled"
    with patch(_PUT, return_value=_failed(403, reason)):
        with pytest.raises(ProjectBudgetError) as raised:
            service.update("g-1", total_amount=10)
    assert raised.value.kind == "unavailable"
    assert raised.value.status == 403
    assert raised.value.project is None


def test_a_403_with_another_reason_on_update_is_access_denied(service):
    with patch(_PUT, return_value=_failed(403, "Admin role required")):
        with pytest.raises(ProjectBudgetError) as raised:
            service.update("g-1", total_amount=10)
    assert raised.value.kind == "access_denied"
    assert raised.value.status == 403
    assert raised.value.reason == "Admin role required"
    assert raised.value.project is None


def test_a_404_on_update_stays_the_raw_http_error(service):
    with patch(_PUT, return_value=_failed(404, "Project budget group not found")):
        with pytest.raises(requests.exceptions.HTTPError) as raised:
            service.update("g-1", total_amount=10)
    assert type(raised.value) is requests.exceptions.HTTPError
    assert raised.value.response.status_code == 404


def test_a_409_on_update_stays_the_raw_http_error(service):
    with patch(_PUT, return_value=_failed(409, "Conflict")):
        with pytest.raises(requests.exceptions.HTTPError) as raised:
            service.update("g-1", total_amount=10)
    assert type(raised.value) is requests.exceptions.HTTPError
    assert raised.value.response.status_code == 409


def test_a_500_on_update_stays_the_raw_http_error(service):
    with patch(_PUT, return_value=_failed(500, "boom")):
        with pytest.raises(requests.exceptions.HTTPError) as raised:
            service.update("g-1", total_amount=10)
    assert type(raised.value) is requests.exceptions.HTTPError
    assert raised.value.response.status_code == 500


def test_a_network_failure_on_update_passes_through_unchanged(service):
    failure = requests.exceptions.ConnectionError("down")
    with patch(_PUT, side_effect=failure):
        with pytest.raises(requests.exceptions.ConnectionError) as raised:
            service.update("g-1", total_amount=10)
    assert raised.value is failure
