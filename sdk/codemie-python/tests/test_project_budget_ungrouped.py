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

"""Budgets outside any group: the no-budget error, the flag and the assign refusal."""

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
import requests

from codemie_sdk.models.project_budget import ProjectBudgetError
from codemie_sdk.services.project_budget_errors import platform_reason
from codemie_sdk.services.project_budget_groups import ProjectBudgetGroupsService

_API = "https://api.example.com"
_GROUPS = f"{_API}/v1/admin/project-budget-groups"
_LIST = f"{_API}/v1/projects"
_DETAIL_URL = f"{_API}/v1/projects/p"

_DETAIL = dict(
    name="p",
    project_type="shared",
    created_by="u",
    created_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    user_count=0,
    admin_count=0,
    members=[],
)


def _response(status: int, body=None) -> MagicMock:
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


def _budget_item(name: str, category: str) -> dict:
    return dict(
        budget_id=f"{name}-{category}",
        name=name,
        budget_category=category,
        soft_budget=8.0,
        max_budget=10.0,
        budget_duration="30d",
        member_count=1,
        allocated_member_budget_total=5.0,
    )


def _list_page(budgets) -> dict:
    item = dict(
        name="p",
        project_type="shared",
        user_count=0,
        admin_count=0,
    )
    if budgets is not None:
        item["budgets"] = budgets
    return {
        "data": [item],
        "pagination": {"total": 1, "page": 0, "per_page": 100},
    }


def _group(group_id="g-new", categories=None, deleted_at=None) -> dict:
    return dict(
        group_id=group_id,
        project_name="p",
        name="p",
        budget_duration="30d",
        total_amount=100.0,
        created_by="u",
        deleted_at=deleted_at,
        categories=categories or [],
    )


class Platform:
    """Routes requests by URL and records every call."""

    def __init__(self, *, groups=None, listing=None, detail=None):
        self.groups = groups if groups is not None else {"items": [], "total": 0}
        self.listing = listing
        self.detail = detail
        self.gets: list[str] = []
        self.posts: list[str] = []
        self.deletes: list[str] = []
        self.searches: list[str | None] = []

    def get(self, url, **kwargs):
        self.gets.append(url)
        if url == _LIST:
            self.searches.append(kwargs.get("params", {}).get("search"))
        if url == _DETAIL_URL:
            return self.detail if self.detail is not None else _response(200, _DETAIL)
        if url == _GROUPS:
            return _response(200, self.groups)
        if url == _LIST:
            if isinstance(self.listing, BaseException):
                raise self.listing
            return self.listing
        raise AssertionError(f"unexpected GET {url}")

    def list_calls(self) -> int:
        return self.gets.count(_LIST)

    def group_reads(self) -> int:
        return self.gets.count(_GROUPS)


def _run(platform: Platform, call):
    service = ProjectBudgetGroupsService(_API, "token")
    post = MagicMock(return_value=_response(201, _group()))
    delete = MagicMock(return_value=_response(204))
    with (
        patch("codemie_sdk.utils.http.requests.get", side_effect=platform.get),
        patch("codemie_sdk.utils.http.requests.post", post),
        patch("codemie_sdk.utils.http.requests.delete", delete),
    ):
        try:
            result = call(service)
            error = None
        except ProjectBudgetError as raised:
            result, error = None, raised
    return result, error, post, delete


_ACTIONS = {
    "get_budget": lambda s: s.get_budget("p"),
    "get_members": lambda s: s.get_members("p"),
    "remove": lambda s: s.remove("p"),
    "reset_project_budget": lambda s: s.reset_project_budget("p"),
    "rebalance_project_budget": lambda s: s.rebalance_project_budget("p"),
}


@pytest.mark.parametrize("action", list(_ACTIONS))
def test_ungrouped_budgets_make_no_budget_say_so_with_the_flag_true(action):
    platform = Platform(listing=_response(200, _list_page([_budget_item("p", "cli")])))
    _, error, post, delete = _run(platform, _ACTIONS[action])

    assert error.kind == "no_budget"
    assert error.has_ungrouped_budgets is True
    assert error.project == "p"
    assert "budgets outside any budget group" in str(error)
    assert "p" in str(error)
    assert platform.list_calls() == 1
    assert post.call_count == 0
    assert delete.call_count == 0


@pytest.mark.parametrize("action", list(_ACTIONS))
def test_empty_budget_list_keeps_the_original_message_with_the_flag_false(action):
    platform = Platform(listing=_response(200, _list_page([])))
    _, error, post, delete = _run(platform, _ACTIONS[action])

    assert error.kind == "no_budget"
    assert error.has_ungrouped_budgets is False
    assert str(error) == "project has no budget: p"
    assert post.call_count == delete.call_count == 0


@pytest.mark.parametrize("action", list(_ACTIONS))
@pytest.mark.parametrize(
    ("label", "listing"),
    [
        ("budgets absent (enforcement off)", lambda: _response(200, _list_page(None))),
        (
            "project not on the page",
            lambda: _response(
                200,
                {"data": [], "pagination": {"total": 0, "page": 0, "per_page": 100}},
            ),
        ),
    ],
)
def test_an_undecidable_list_keeps_the_original_message_and_the_flag_unset(
    label, listing, action
):
    platform = Platform(listing=listing())
    _, error, post, _ = _run(platform, _ACTIONS[action])

    assert error.kind == "no_budget"
    assert error.has_ungrouped_budgets is None
    assert str(error) == "project has no budget: p"
    assert post.call_count == 0


@pytest.mark.parametrize("action", list(_ACTIONS))
@pytest.mark.parametrize(
    "listing",
    [
        requests.exceptions.HTTPError("500", response=_response(500)),
        _response(200, {"data": "not a list"}),
        requests.exceptions.ConnectionError("connection reset"),
        requests.exceptions.Timeout("read timed out"),
    ],
    ids=["http-error", "malformed-body", "connection-error", "timeout"],
)
def test_a_failed_list_read_keeps_the_no_budget_error_and_drops_the_secondary_failure(
    listing, action
):
    platform = Platform(listing=listing)
    _, error, _, _ = _run(platform, _ACTIONS[action])

    assert error.kind == "no_budget"
    assert error.has_ungrouped_budgets is None
    assert str(error) == "project has no budget: p"
    assert error.cause is None


def test_the_matching_project_is_found_among_other_projects_on_the_page():
    other = _list_page([_budget_item("x", "cli")])["data"][0] | {"name": "other"}
    page = _list_page([_budget_item("p", "cli")])
    page["data"].insert(0, other)
    platform = Platform(listing=_response(200, page))
    _, error, _, _ = _run(platform, _ACTIONS["get_budget"])

    assert error.kind == "no_budget"
    assert error.has_ungrouped_budgets is True


def test_an_active_group_makes_no_list_read():
    platform = Platform(
        groups={"items": [_group(categories=[])], "total": 1},
        listing=_response(200, _list_page([_budget_item("p", "cli")])),
    )
    group, error, _, _ = _run(platform, _ACTIONS["get_budget"])

    assert error is None
    assert group.group_id == "g-new"
    assert platform.list_calls() == 0


def test_removing_with_no_active_group_is_no_budget_with_zero_deletes():
    platform = Platform(
        groups={"items": [_group(deleted_at="2026-01-01T00:00:00Z")], "total": 1}
    )
    _, error, _, delete = _run(platform, _ACTIONS["remove"])

    assert error.kind == "no_budget"
    assert str(error) == "project has no budget: p"
    assert delete.call_count == 0


def test_assign_refuses_before_the_post_when_a_listed_budget_shares_a_requested_category():
    platform = Platform(listing=_response(200, _list_page([_budget_item("p", "cli")])))
    _, error, post, _ = _run(
        platform,
        lambda s: s.assign("p", "30d", total_amount=100.0, categories={"cli": 30}),
    )

    assert error.kind == "already_has_budget"
    assert error.has_ungrouped_budgets is True
    assert "budgets outside any budget group" in str(error)
    assert post.call_count == 0
    assert platform.list_calls() == 1


def test_assign_proceeds_to_the_post_when_the_listed_budget_is_in_another_category():
    platform = Platform(
        listing=_response(200, _list_page([_budget_item("p", "premium_models")]))
    )
    result, error, post, _ = _run(
        platform,
        lambda s: s.assign("p", "30d", total_amount=100.0, categories={"cli": 30}),
    )

    assert error is None
    assert result.group_id == "g-new"
    assert post.call_count == 1
    assert platform.list_calls() == 1


def test_a_5xx_create_with_budgets_outside_any_group_keeps_its_type_and_adds_the_note():
    error, post = _failed_assign(
        _response(200, _list_page([_budget_item("p", "premium_models")])),
        _response(500, {"error": {"message": "boom", "details": "d"}}),
    )
    assert type(error) is requests.exceptions.HTTPError
    assert error.response.status_code == 500
    assert str(error) == f"500 error {_NOTE}"
    assert not hasattr(error, "has_ungrouped_budgets")
    assert platform_reason(error) == "boom: d"
    assert post.call_count == 1


_NOTE = "The project also has per-category budgets outside any group."


def _failed_assign(listing, failure):
    """Run assign with a failing create and return the raised error and the POST mock."""
    platform = Platform(listing=listing)
    service = ProjectBudgetGroupsService(_API, "token")
    post = (
        MagicMock(side_effect=failure)
        if isinstance(failure, BaseException)
        else MagicMock(return_value=failure)
    )
    with (
        patch("codemie_sdk.utils.http.requests.get", side_effect=platform.get),
        patch("codemie_sdk.utils.http.requests.post", post),
        pytest.raises(Exception) as caught,
    ):
        service.assign("p", "30d", total_amount=100.0, categories={"cli": 30})
    return caught.value, post


def _listed_outside_a_group():
    return _response(200, _list_page([_budget_item("p", "premium_models")]))


def test_a_409_with_budgets_outside_any_group_keeps_its_kind_and_names_the_budgets():
    error, post = _failed_assign(
        _listed_outside_a_group(), _response(409, {"error": {"message": "exists"}})
    )
    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "already_has_budget"
    assert str(error) == "project has budgets outside any budget group: p. exists"
    assert "Increase" not in str(error)
    assert error.status == 409
    assert error.reason == "exists"
    assert error.has_ungrouped_budgets is True
    assert isinstance(error.cause, requests.exceptions.HTTPError)
    assert post.call_count == 1


def test_a_409_with_no_budgets_outside_any_group_has_no_note():
    error, _ = _failed_assign(
        _response(200, _list_page([])), _response(409, {"error": {"message": "exists"}})
    )
    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "already_has_budget"
    assert _NOTE not in str(error)
    assert error.has_ungrouped_budgets is False
    assert error.status == 409
    assert error.reason == "exists"


@pytest.mark.parametrize(
    "listing",
    [
        lambda: _response(200, _list_page(None)),
        lambda: _response(
            200, {"data": [], "pagination": {"total": 0, "page": 0, "per_page": 100}}
        ),
        lambda: requests.exceptions.ConnectionError("down"),
    ],
    ids=["budgets absent", "project not on the page", "list read fails"],
)
def test_a_409_the_list_read_could_not_decide_leaves_the_flag_unset(listing):
    error, post = _failed_assign(
        listing(), _response(409, {"error": {"message": "exists"}})
    )
    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "already_has_budget"
    assert _NOTE not in str(error)
    assert error.has_ungrouped_budgets is None
    assert error.status == 409
    assert post.call_count == 1


def test_a_400_with_budgets_outside_any_group_keeps_its_type_and_adds_the_note():
    error, post = _failed_assign(
        _listed_outside_a_group(), _response(400, {"error": {"message": "bad name"}})
    )
    assert type(error) is requests.exceptions.HTTPError
    assert error.response.status_code == 400
    assert str(error) == f"400 error {_NOTE}"
    assert not hasattr(error, "has_ungrouped_budgets")
    assert platform_reason(error) == "bad name"
    assert post.call_count == 1


@pytest.mark.parametrize(
    "failure",
    [
        requests.exceptions.ConnectionError("reset"),
        requests.exceptions.Timeout("timed out"),
    ],
    ids=["connection", "timeout"],
)
def test_a_network_failure_with_budgets_outside_any_group_keeps_its_type_and_adds_the_note(
    failure,
):
    original = str(failure)
    error, post = _failed_assign(_listed_outside_a_group(), failure)
    assert error is failure
    assert type(error) is type(failure)
    assert str(error) == f"{original} {_NOTE}"
    assert not hasattr(error, "has_ungrouped_budgets")
    assert post.call_count == 1


def test_a_403_with_budgets_outside_any_group_is_access_denied_with_no_note():
    error, _ = _failed_assign(
        _listed_outside_a_group(), _response(403, {"error": {"message": "forbidden"}})
    )
    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "access_denied"
    assert error.status == 403
    assert error.reason == "forbidden"
    assert str(error) == "forbidden"
    assert error.has_ungrouped_budgets is None


@pytest.mark.parametrize("status", [403, 500])
def test_assign_proceeds_when_the_list_read_fails_with_a_status(status):
    platform = Platform(listing=_response(status))
    result, error, post, _ = _run(
        platform,
        lambda s: s.assign("p", "30d", total_amount=100.0, categories={"cli": 30}),
    )
    assert error is None
    assert result.group_id == "g-new"
    assert post.call_count == 1


def test_assign_proceeds_when_the_list_read_fails():
    platform = Platform(listing=requests.exceptions.ConnectionError("down"))
    result, error, post, _ = _run(
        platform,
        lambda s: s.assign("p", "30d", total_amount=100.0, categories={"cli": 30}),
    )

    assert error is None
    assert result.group_id == "g-new"
    assert post.call_count == 1


def test_assign_409_stays_plain_already_has_budget_with_no_extra_read():
    platform = Platform(listing=_response(200, _list_page([])))
    service = ProjectBudgetGroupsService(_API, "token")
    post = MagicMock(
        return_value=_response(409, {"error": {"message": "already exists"}})
    )
    with (
        patch("codemie_sdk.utils.http.requests.get", side_effect=platform.get),
        patch("codemie_sdk.utils.http.requests.post", post),
    ):
        with pytest.raises(ProjectBudgetError) as caught:
            service.assign("p", "30d", total_amount=100.0, categories={"cli": 30})

    assert caught.value.kind == "already_has_budget"
    assert caught.value.has_ungrouped_budgets is False
    assert _NOTE not in str(caught.value)
    assert post.call_count == 1
    assert platform.list_calls() == 1


@pytest.mark.parametrize(
    "display_name",
    ["Pretty Name", None],
    ids=["with a display name", "without a display name"],
)
def test_the_ungrouped_read_searches_the_technical_name_not_the_display_name(
    display_name,
):
    platform = Platform(
        listing=_response(200, _list_page([])),
        detail=_response(200, _DETAIL | {"display_name": display_name}),
    )
    _, error, _, _ = _run(platform, _ACTIONS["remove"])

    assert error.kind == "no_budget"
    assert platform.searches == ["p"]
    assert platform.list_calls() == 1


def test_mocked_remove_then_assign_again_is_not_blocked_by_ungrouped_budgets():
    platform = Platform(listing=_response(200, _list_page([])))

    result, error, post, _ = _run(
        platform,
        lambda s: s.assign("p", "30d", total_amount=100.0, categories={"cli": 30}),
    )
    assert error is None
    assert result.group_id == "g-new"
    assert post.call_count == 1

    platform.groups = {"items": [_group(group_id="g-new")], "total": 1}
    _, error, _, delete = _run(platform, _ACTIONS["remove"])
    assert error is None
    assert delete.call_count == 1
    assert delete.call_args.kwargs["url"] == f"{_GROUPS}/g-new"

    platform.groups = {
        "items": [_group(group_id="g-new", deleted_at="2026-01-02T00:00:00Z")],
        "total": 1,
    }
    _, error, _, _ = _run(platform, _ACTIONS["get_budget"])
    assert error.kind == "no_budget"
    assert error.has_ungrouped_budgets is False

    result, error, post, _ = _run(
        platform,
        lambda s: s.assign("p", "30d", total_amount=100.0, categories={"cli": 30}),
    )
    assert error is None
    assert result.group_id == "g-new"
    assert post.call_count == 1
    assert platform.list_calls() == 3
