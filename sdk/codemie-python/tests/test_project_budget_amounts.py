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

"""Assign with amounts, driven by the shared amounts case table."""

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.project_budget import ProjectBudgetError
from codemie_sdk.services.project_budget_groups import ProjectBudgetGroupsService
from codemie_sdk.services.project_budget_rules import resolve_amounts

_API = "https://api.example.com"
_GROUPS = f"{_API}/v1/admin/project-budget-groups"
_LIST = f"{_API}/v1/projects"
CASES = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "shared-test-cases"
        / "project-budget-amounts.json"
    ).read_text(encoding="utf-8")
)
_SPECIAL_NUMBERS = {
    "NaN": float("nan"),
    "Infinity": float("inf"),
    "-Infinity": float("-inf"),
}


def _num(value):
    """JSON cannot hold NaN or Infinity: the case table writes them as strings."""
    return _SPECIAL_NUMBERS[value] if isinstance(value, str) else value


def _response(status: int, body) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.content = b"{}"
    response.json.return_value = body
    response.text = json.dumps(body)
    if status >= 400:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"{status} error", response=response
        )
    return response


_DETAIL = dict(
    name="p",
    project_type="shared",
    created_by="u",
    created_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    user_count=0,
    admin_count=0,
    members=[],
)


def _created() -> dict:
    return dict(
        group_id="g-new",
        project_name="p",
        name="p",
        budget_duration="30d",
        total_amount=100.0,
        created_by="u",
        categories=[],
    )


def _get(url, **kwargs):
    if "/v1/projects/" in url:
        return _response(200, _DETAIL)
    if url == _GROUPS:
        return _response(200, {"items": [], "total": 0})
    if url == _LIST:
        return _response(
            200, {"data": [], "pagination": {"total": 0, "page": 0, "per_page": 100}}
        )
    raise AssertionError(f"unexpected GET {url}")


def _assign(case: dict):
    service = ProjectBudgetGroupsService(_API, "token")
    categories = (
        {k: _num(v) for k, v in case["categories"].items()}
        if case["categories"] is not None
        else None
    )
    amounts = (
        {k: _num(v) for k, v in case["category_amounts"].items()}
        if case["category_amounts"] is not None
        else None
    )
    total = _num(case["total"]) if case["total"] is not None else None
    get = MagicMock(side_effect=_get)
    post = MagicMock(return_value=_response(201, _created()))
    with (
        patch("codemie_sdk.utils.http.requests.get", get),
        patch("codemie_sdk.utils.http.requests.post", post),
    ):
        try:
            service.assign(
                "p",
                case["duration"],
                total_amount=total,
                categories=categories,
                category_amounts=amounts,
            )
            error = None
        except ProjectBudgetError as raised:
            error = raised
    return error, get, post


def test_case_table_is_not_empty():
    assert CASES


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_amounts_case(case):
    error, get, post = _assign(case)
    expect = case["expect"]
    if "error" in expect:
        assert error is not None, "expected a rejection"
        assert error.kind == "invalid_request"
        assert expect["error"] in str(error)
        assert get.call_count == 0
        assert post.call_count == 0
        return

    assert error is None
    assert post.call_count == 1
    body = post.call_args.kwargs["json"]
    assert body["total_amount"] == expect["total"]
    assert body["categories"] == {
        name: {"pct": pct} for name, pct in expect["split"].items()
    }
    assert "category_amounts" not in body


def test_a_successful_amounts_assign_reads_three_times_and_posts_once():
    case = next(
        c for c in CASES if c["name"] == "platform and cli amounts give 70 and 30"
    )
    _, get, post = _assign(case)
    assert get.call_count == 3  # existence, active-group check, ungrouped check
    assert post.call_count == 1


def test_resolve_amounts_sums_the_amounts_into_the_total():
    assert resolve_amounts({"platform": 1400, "cli": 600}) == (
        2000,
        {"platform": 70.0, "cli": 30.0},
    )


def test_resolve_amounts_keeps_a_given_total_equal_to_the_sum():
    assert resolve_amounts({"platform": 1400, "cli": 600}, 2000) == (
        2000,
        {"platform": 70.0, "cli": 30.0},
    )


@pytest.mark.parametrize("total", [1999.99, 2000.01])
def test_resolve_amounts_refuses_a_given_total_that_differs_from_the_sum(total):
    with pytest.raises(ProjectBudgetError) as caught:
        resolve_amounts({"platform": 1400, "cli": 600}, total)
    assert caught.value.kind == "invalid_request"
    assert "does not match the sum" in str(caught.value)


def test_a_non_numeric_amount_is_not_finite():
    with pytest.raises(ProjectBudgetError) as caught:
        resolve_amounts({"platform": "x"})
    assert "must be finite" in str(caught.value)


def test_huge_finite_amounts_do_not_overflow_the_rounding():
    total, split = resolve_amounts({"platform": 1e300, "cli": 1e300})
    assert split == {"platform": 50.0, "cli": 50.0}
    assert total == 2e300


def test_a_category_too_small_to_keep_is_refused_by_name():
    with pytest.raises(ProjectBudgetError) as caught:
        resolve_amounts({"platform": 1e9, "cli": 0.001})
    assert caught.value.kind == "invalid_request"
    assert "amount for cli is too small to represent" in str(caught.value)


def test_a_category_that_underflows_before_rounding_is_refused_not_dropped():
    with pytest.raises(ProjectBudgetError) as caught:
        resolve_amounts({"platform": 1e300, "cli": 1e-300})
    assert caught.value.kind == "invalid_request"
    assert "amount for cli is too small to represent" in str(caught.value)
