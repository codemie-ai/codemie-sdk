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

"""Typed budget calls and the project list translate platform failures through the shared table."""

import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.project_budget import ProjectBudgetError
from codemie_sdk.services.project import ProjectService
from codemie_sdk.services.project_budget_groups import ProjectBudgetGroupsService

_API = "https://api.example.com"
_GROUPS = f"{_API}/v1/admin/project-budget-groups"
_LIST = f"{_API}/v1/projects"
CASES = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "shared-test-cases"
        / "project-budget-errors.json"
    ).read_text(encoding="utf-8")
)
_DETAIL = dict(
    name="p",
    project_type="shared",
    created_by="u",
    created_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    user_count=0,
    admin_count=0,
    members=[],
)
_GROUP_LIST = {"items": [], "total": 0}


def _response(status: int, body=None, text: str | None = None) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.content = b"{}"
    if text is not None:
        response.text = text
        response.json.side_effect = ValueError("not JSON")
    else:
        response.text = json.dumps(body)
        response.json.return_value = body
    if status >= 400:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"{status} error", response=response
        )
    return response


def _case_response(case: dict) -> MagicMock:
    return _response(case["status"], case.get("body"), case.get("body_text"))


class _Routes:
    """Answers requests.get by URL: project detail, group list, project list."""

    def __init__(self, detail=None, groups=None, project_list=None):
        self.detail = detail or _response(200, _DETAIL)
        self.groups = groups or _response(200, _GROUP_LIST)
        self.project_list = project_list or _response(
            200, {"data": [], "pagination": {"total": 0, "page": 0, "per_page": 20}}
        )
        self.urls: list[str] = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        if "/v1/projects/" in url:
            return self.detail
        if url == _GROUPS:
            return self.groups
        if url == _LIST:
            return self.project_list
        raise AssertionError(f"unexpected GET {url}")

    def group_calls(self):
        return [url for url in self.urls if url.startswith(_GROUPS)]


_TYPED = [case for case in CASES if case["call"] == "typed"]
_LIST_CASES = [case for case in CASES if case["call"] == "list"]


@pytest.mark.parametrize("case", _TYPED, ids=[c["name"] for c in _TYPED])
def test_shared_case_on_a_typed_call_is_mapped_or_propagates(case):
    routes = _Routes(groups=_case_response(case))
    service = ProjectBudgetGroupsService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.get", side_effect=routes.get):
        expect = case["expect"]
        if expect["kind"] == "unmapped":
            with pytest.raises(requests.exceptions.HTTPError) as caught:
                service.get_budget("p")
            assert caught.value.response.status_code == case["status"]
            return
        with pytest.raises(ProjectBudgetError) as caught:
            service.get_budget("p")
    assert caught.value.kind == expect["kind"]
    assert caught.value.status == expect["status"]
    assert caught.value.project == "p"
    assert caught.value.reason
    if "reason" in expect:
        assert caught.value.reason == expect["reason"]
    if "reason_contains" in expect:
        assert expect["reason_contains"] in caught.value.reason


@pytest.mark.parametrize("case", _LIST_CASES, ids=[c["name"] for c in _LIST_CASES])
def test_shared_case_on_the_project_list_uses_the_enforcement_rule_only(case):
    routes = _Routes(project_list=_case_response(case))
    projects = ProjectService(_API, "token")
    filtered = case.get("filter", False)
    with patch("codemie_sdk.utils.http.requests.get", side_effect=routes.get):
        if case["expect"]["kind"] == "unmapped":
            with pytest.raises(requests.exceptions.HTTPError) as caught:
                projects.list_projects(has_assigned_budgets=filtered)
            assert caught.value.response.status_code == case["status"]
            return
        with pytest.raises(ProjectBudgetError) as caught:
            projects.list_projects(has_assigned_budgets=filtered)
    assert caught.value.kind == "unavailable"
    assert caught.value.status == 400


def test_budget_category_filter_counts_as_a_filter_on_the_list():
    case = next(
        c
        for c in _LIST_CASES
        if c["name"] == "enforcement 400 with a category filter is unavailable"
    )
    routes = _Routes(project_list=_case_response(case))
    projects = ProjectService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.get", side_effect=routes.get):
        with pytest.raises(ProjectBudgetError) as caught:
            projects.list_projects(budget_category="cli")
    assert caught.value.kind == "unavailable"


def test_existence_read_404_is_project_not_found_with_zero_group_calls():
    routes = _Routes(detail=_response(404, {"error": {"message": "Project not found"}}))
    service = ProjectBudgetGroupsService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.get", side_effect=routes.get):
        with pytest.raises(ProjectBudgetError) as caught:
            service.get_budget("p")
    assert caught.value.kind == "project_not_found"
    assert routes.group_calls() == []


def test_group_read_404_is_not_remapped_to_project_not_found():
    routes = _Routes(
        groups=_response(404, {"error": {"message": "Project budget group not found"}})
    )
    service = ProjectBudgetGroupsService(_API, "token")
    with patch("codemie_sdk.utils.http.requests.get", side_effect=routes.get):
        with pytest.raises(requests.exceptions.HTTPError) as caught:
            service.get_budget("p")
    assert caught.value.response.status_code == 404


def test_access_denied_is_raised_from_every_typed_method_with_the_same_kind():
    case = next(
        c
        for c in CASES
        if c["name"] == "role denial naming the project is access_denied"
    )
    routes = _Routes(groups=_case_response(case))
    service = ProjectBudgetGroupsService(_API, "token")
    calls = [
        lambda: service.get_budget("p"),
        lambda: service.get_members("p"),
        lambda: service.reset("p"),
        lambda: service.rebalance("p"),
        lambda: service.remove("p"),
    ]
    with patch("codemie_sdk.utils.http.requests.get", side_effect=routes.get):
        for call in calls:
            with pytest.raises(ProjectBudgetError) as caught:
                call()
            assert caught.value.kind == "access_denied"
            assert caught.value.status == 403
            assert caught.value.project == "p"


def test_member_read_403_during_an_action_stays_the_raw_error_in_members_error():
    group = {
        "group_id": "g-1",
        "project_name": "p",
        "name": "p",
        "budget_duration": "30d",
        "total_amount": 100.0,
        "created_by": "u",
        "deleted_at": None,
        "categories": [
            {
                "budget_id": "b-1",
                "category": "platform",
                "max_budget": 10.0,
                "soft_budget": 8.0,
                "budget_duration": "30d",
                "member_count": 1,
                "allocated_member_budget_total": 5.0,
            }
        ],
    }
    routes = _Routes(groups=_response(200, {"items": [group], "total": 1}))
    member_error = requests.exceptions.HTTPError(
        "403", response=_response(403, {"error": {"message": "Access denied"}})
    )

    def get(url, **kwargs):
        if "/members" in url:
            raise member_error
        return routes.get(url, **kwargs)

    service = ProjectBudgetGroupsService(_API, "token")
    with (
        patch("codemie_sdk.utils.http.requests.get", side_effect=get),
        patch(
            "codemie_sdk.utils.http.requests.post",
            return_value=_response(200, group),
        ),
    ):
        result = service.reset("p")
    assert result.members_error is member_error
    assert result.members == []
