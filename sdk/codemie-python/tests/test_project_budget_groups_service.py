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

"""Unit tests for the typed project budget reads and remove."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
import requests
from pydantic import ValidationError

from codemie_sdk.models.project_budget import (
    ProjectBudgetActionResult,
    ProjectBudgetError,
    ProjectBudgetGroup,
    ProjectBudgetMember,
)
from codemie_sdk.client.client import CodeMieClient
from codemie_sdk.services.project import ProjectService
from codemie_sdk.services.project_budget_groups import ProjectBudgetGroupsService

_API = "https://api.example.com"
_GROUPS = f"{_API}/v1/admin/project-budget-groups"

_DETAIL = dict(
    name="p",
    project_type="shared",
    created_by="u",
    created_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    user_count=0,
    admin_count=0,
    members=[],
)


def _category(budget_id: str, category: str) -> dict:
    return dict(
        budget_id=budget_id,
        category=category,
        max_budget=10.0,
        soft_budget=8.0,
        budget_duration="30d",
        member_count=1,
        allocated_member_budget_total=5.0,
    )


def _group(group_id="g-1", deleted_at=None, categories=None) -> dict:
    return dict(
        group_id=group_id,
        project_name="p",
        name="p",
        budget_duration="30d",
        total_amount=100.0,
        created_by="u",
        deleted_at=deleted_at,
        categories=categories
        if categories is not None
        else [_category("b-platform", "platform"), _category("b-cli", "cli")],
    )


def _member(user_id: str, budget_id: str, sync_status=None) -> dict:
    return dict(
        user_id=user_id,
        allocation_mode="auto",
        allocated_soft_budget=1.0,
        allocated_max_budget=2.0,
        sync_status=sync_status,
        budget_id=budget_id,
    )


def _response(status: int, body=None) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.content = b"" if body is None else b"{}"
    response.json.return_value = body
    if status >= 400:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"{status} error", response=response
        )
    return response


class Api:
    """Routes patched requests.get by URL and records every call."""

    def __init__(self, detail=200, groups=None, members=None, groups_status=200):
        self.detail = detail
        self.groups = groups if groups is not None else [_group()]
        self.members = members or {}
        self.groups_status = groups_status
        self.gets: list[tuple[str, dict | None]] = []

    def get(self, url, **kwargs):
        self.gets.append((url, kwargs.get("params")))
        if "/v1/projects/" in url:
            return _response(self.detail, _DETAIL)
        if url == _GROUPS:
            return _response(
                self.groups_status, {"items": self.groups, "total": len(self.groups)}
            )
        budget_id = url.split("/project-budgets/")[1].removesuffix("/members")
        return _response(200, {"data": self.members.get(budget_id, [])})

    def group_calls(self):
        return [call for call in self.gets if call[0].startswith(_GROUPS)]


@pytest.fixture
def service() -> ProjectBudgetGroupsService:
    return ProjectBudgetGroupsService(_API, "token")


def _patched(api: Api):
    return patch("codemie_sdk.utils.http.requests.get", side_effect=api.get)


def test_client_exposes_the_budget_groups_service():
    with patch("codemie_sdk.client.client.KeycloakCredentials") as credentials:
        credentials.return_value.get_token.return_value = "t"
        client = CodeMieClient(
            auth_server_url="https://auth.example.com",
            auth_realm_name="realm",
            codemie_api_domain=_API,
            auth_client_id="id",
            auth_client_secret="secret",
        )
    assert isinstance(client.project_budget_groups, ProjectBudgetGroupsService)


def test_already_has_budget_message_names_increase_decrease_and_set_total(service):
    api = AssignApi(before=[_group("live")])
    error, post = _assign(
        service, api, _response(201, _created_group()), "p", **_ASSIGN
    )
    assert error.kind == "already_has_budget"
    for phrase in ("increase", "decrease", "set total"):
        assert phrase in str(error).lower()
    post.assert_not_called()


def test_constructor_keeps_three_positional_arguments_and_builds_a_project_service():
    service = ProjectBudgetGroupsService(_API, "token", True)
    assert isinstance(service._projects, ProjectService)


def test_constructor_accepts_a_project_service():
    projects = ProjectService(_API, "token")
    service = ProjectBudgetGroupsService(_API, "token", project_service=projects)
    assert service._projects is projects


def test_get_budget_returns_the_active_group_as_a_model(service):
    api = Api(groups=[_group("g-old", deleted_at="2026-01-02T00:00:00"), _group()])
    with _patched(api):
        group = service.get_budget("p")

    assert isinstance(group, ProjectBudgetGroup)
    assert group.group_id == "g-1"
    assert [c.category for c in group.categories] == ["platform", "cli"]
    assert api.group_calls() == [(_GROUPS, {"project_name": "p"})]


def test_unknown_project_is_project_not_found_and_makes_no_group_call(service):
    api = Api(detail=404)
    with _patched(api), pytest.raises(ProjectBudgetError) as caught:
        service.get_budget("ghost")

    assert caught.value.kind == "project_not_found"
    assert caught.value.project == "ghost"
    assert "ghost" in str(caught.value)
    assert api.group_calls() == []
    assert isinstance(caught.value.cause, requests.exceptions.HTTPError)


@pytest.mark.parametrize("name", ["", "   ", None])
def test_blank_project_name_is_invalid_request_with_zero_calls(service, name):
    api = Api()
    with _patched(api), pytest.raises(ProjectBudgetError) as caught:
        service.get_budget(name)

    assert caught.value.kind == "invalid_request"
    assert api.gets == []


@pytest.mark.parametrize("method", ["get_budget", "get_members", "remove"])
def test_every_typed_method_rejects_a_blank_name_locally(service, method):
    api = Api()
    with (
        _patched(api),
        patch("codemie_sdk.utils.http.requests.delete") as delete,
        pytest.raises(ProjectBudgetError) as caught,
    ):
        getattr(service, method)("")

    assert caught.value.kind == "invalid_request"
    assert api.gets == []
    delete.assert_not_called()


def test_list_with_only_a_removed_group_is_no_budget(service):
    api = Api(groups=[_group(deleted_at="2026-01-02T00:00:00")])
    with _patched(api), pytest.raises(ProjectBudgetError) as caught:
        service.get_budget("p")

    assert caught.value.kind == "no_budget"
    assert "p" in str(caught.value)


def test_two_active_groups_is_multiple_active_groups(service):
    api = Api(groups=[_group("g-1"), _group("g-2")])
    with _patched(api), pytest.raises(ProjectBudgetError) as caught:
        service.get_budget("p")

    assert caught.value.kind == "multiple_active_groups"


@pytest.mark.parametrize("name", ["a/b", "a?b", "a#b", "a b", "a/b?c#d e"])
def test_names_reach_the_wire_encoded_for_detail_path_and_group_query(service, name):
    api = Api()
    with _patched(api):
        service.get_budget(name)

    detail_url, _ = api.gets[0]
    assert detail_url.startswith(f"{_API}/v1/projects/")
    path = detail_url.removeprefix(f"{_API}/v1/projects/")
    assert "/" not in path and "?" not in path and "#" not in path and " " not in path
    # the group list receives the raw value as a params entry; requests encodes it
    assert api.group_calls() == [(_GROUPS, {"project_name": name})]


def test_group_list_query_is_encoded_by_requests():
    prepared = requests.Request(
        "GET", _GROUPS, params={"project_name": "a/b?c#d e"}
    ).prepare()
    assert prepared.url == f"{_GROUPS}?project_name=a%2Fb%3Fc%23d+e"


def test_403_from_the_list_is_access_denied_with_the_status_and_cause(service):
    api = Api(groups_status=403)
    with _patched(api), pytest.raises(ProjectBudgetError) as caught:
        service.get_budget("p")

    assert caught.value.kind == "access_denied"
    assert caught.value.status == 403
    assert caught.value.project == "p"
    assert isinstance(caught.value.cause, requests.exceptions.HTTPError)


@pytest.mark.parametrize("status", [401, 500])
def test_non_404_detail_errors_propagate_unchanged_and_skip_the_group_call(
    service, status
):
    api = Api(detail=status)
    with _patched(api), pytest.raises(requests.exceptions.HTTPError) as caught:
        service.get_budget("p")

    assert caught.value.response.status_code == status
    assert api.group_calls() == []


def test_403_on_the_project_read_is_access_denied_with_zero_group_calls(service):
    api = Api(detail=403)
    with _patched(api), pytest.raises(ProjectBudgetError) as caught:
        service.get_budget("p")

    assert caught.value.kind == "access_denied"
    assert caught.value.status == 403
    assert api.group_calls() == []


def test_get_members_reads_each_category_in_order_and_keeps_failed_rows(service):
    api = Api(
        members={
            "b-platform": [_member("u1", "b-platform"), _member("u2", "b-platform")],
            "b-cli": [_member("u3", "b-cli", sync_status="FAILED")],
        }
    )
    with _patched(api):
        members = service.get_members("p")

    assert all(isinstance(m, ProjectBudgetMember) for m in members)
    assert [m.user_id for m in members] == ["u1", "u2", "u3"]
    assert members[2].sync_status == "FAILED"
    member_urls = [url for url, _ in api.gets if url.endswith("/members")]
    assert member_urls == [
        f"{_API}/v1/admin/project-budgets/b-platform/members",
        f"{_API}/v1/admin/project-budgets/b-cli/members",
    ]


def test_get_members_of_a_removed_only_project_is_no_budget(service):
    api = Api(groups=[_group(deleted_at="2026-01-02T00:00:00")])
    with _patched(api), pytest.raises(ProjectBudgetError) as caught:
        service.get_members("p")

    assert caught.value.kind == "no_budget"
    assert [u for u, _ in api.gets if u.endswith("/members")] == []


def test_remove_deletes_the_active_group_by_encoded_id_and_returns_none(service):
    api = Api(groups=[_group("g/1?x#y z")])
    with (
        _patched(api),
        patch(
            "codemie_sdk.utils.http.requests.delete", return_value=_response(204)
        ) as delete,
    ):
        result = service.remove("p")

    assert result is None
    assert delete.call_count == 1
    assert delete.call_args.kwargs["url"] == f"{_GROUPS}/g%2F1%3Fx%23y%20z"


def test_remove_403_is_access_denied(service):
    api = Api()
    with (
        _patched(api),
        patch("codemie_sdk.utils.http.requests.delete", return_value=_response(403)),
        pytest.raises(ProjectBudgetError) as caught,
    ):
        service.remove("p")

    assert caught.value.kind == "access_denied"
    assert caught.value.status == 403
    assert caught.value.project == "p"


def test_remove_then_list_with_the_removed_group_then_get_budget_is_no_budget(service):
    api = Api(groups=[_group("g-1")])
    with (
        _patched(api),
        patch(
            "codemie_sdk.utils.http.requests.delete", return_value=_response(204)
        ) as delete,
    ):
        assert service.get_budget("p").group_id == "g-1"
        service.remove("p")
        # the platform keeps the removed group in the list, with deleted_at set
        api.groups = [_group("g-1", deleted_at="2026-02-01T00:00:00")]
        with pytest.raises(ProjectBudgetError) as caught:
            service.get_budget("p")

    assert delete.call_count == 1
    assert caught.value.kind == "no_budget"


def test_raw_methods_are_untouched(service):
    api = Api()
    with _patched(api):
        raw = service.list_by_project("p")
    assert raw["total"] == 1
    assert raw["items"][0]["group_id"] == "g-1"
    assert api.gets == [(_GROUPS, {"project_name": "p"})]


class AssignApi(Api):
    """Api whose group list is empty until the first POST, then answers ``after``."""

    def __init__(self, before=None, after=None, read_error=None, **kwargs):
        super().__init__(groups=before if before is not None else [], **kwargs)
        self.after = after if after is not None else []
        self.read_error = read_error
        self.posts: list[dict] = []

    def get(self, url, **kwargs):
        if url == _GROUPS and self.posts:
            self.gets.append((url, kwargs.get("params")))
            if self.read_error is not None:
                raise self.read_error
            return _response(200, {"items": self.after, "total": len(self.after)})
        return super().get(url, **kwargs)

    def post_with(self, outcome):
        def post(url, **kwargs):
            self.posts.append(kwargs.get("json"))
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        return post


def _created_group(**overrides) -> dict:
    group = _group(
        "new",
        categories=[_category("n-platform", "platform"), _category("n-cli", "cli")],
    )
    group["total_amount"] = 100.0
    group.update(overrides)
    return group


_ASSIGN = dict(total_amount=100, budget_duration="30d")


def _assign(service, api, outcome, *args, **kwargs):
    """Run assign with HTTP patched; returns (result_or_error, post_mock)."""
    with (
        _patched(api),
        patch(
            "codemie_sdk.utils.http.requests.post", side_effect=api.post_with(outcome)
        ) as post,
    ):
        try:
            return service.assign(*args, **kwargs), post
        except Exception as error:  # noqa: BLE001 - the tests inspect the error
            return error, post


def test_assign_signature_keeps_the_planned_positional_order(service):
    api = AssignApi()
    result, post = _assign(
        service,
        api,
        _response(201, _created_group()),
        "p",
        100,
        "30d",
        {"cli": 30},
        "p",
    )
    assert result.outcome == "created"
    assert post.call_count == 1


@pytest.mark.parametrize(
    ("kwargs", "fragment"),
    [
        (dict(total_amount=0, budget_duration="30d"), "total must be positive"),
        (dict(total_amount=float("nan"), budget_duration="30d"), "must be finite"),
        (dict(total_amount=100, budget_duration="30w"), "duration must match"),
        (dict(_ASSIGN, categories={"gpu": 10}), "unknown category"),
        (dict(_ASSIGN, categories={"cli": 100}), "nothing left for platform"),
        (dict(_ASSIGN, categories={"platform": 50, "cli": 30}), "must sum to 100"),
    ],
)
def test_assign_invalid_input_makes_zero_calls(service, kwargs, fragment):
    api = AssignApi()
    error, post = _assign(service, api, _response(201, _created_group()), "p", **kwargs)

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "invalid_request"
    assert fragment in str(error)
    assert api.gets == []
    post.assert_not_called()


@pytest.mark.parametrize("name", ["", "   ", None])
def test_assign_blank_project_is_invalid_request_with_zero_calls(service, name):
    api = AssignApi()
    error, post = _assign(
        service, api, _response(201, _created_group()), name, **_ASSIGN
    )

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "invalid_request"
    assert api.gets == []
    post.assert_not_called()


def test_assign_unknown_project_is_project_not_found_without_group_call_or_post(
    service,
):
    api = AssignApi(detail=404)
    error, post = _assign(
        service, api, _response(201, _created_group()), "ghost", **_ASSIGN
    )

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "project_not_found"
    assert api.group_calls() == []
    post.assert_not_called()


def test_assign_refuses_an_active_group_and_makes_no_post(service):
    api = AssignApi(
        before=[_group("old", deleted_at="2026-01-02T00:00:00"), _group("live")]
    )
    error, post = _assign(
        service, api, _response(201, _created_group()), "p", **_ASSIGN
    )

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "already_has_budget"
    assert "p" in str(error)
    assert "decrease" in str(error).lower() and "set total" in str(error).lower()
    post.assert_not_called()


def test_assign_with_two_active_groups_is_multiple_active_groups_and_no_post(service):
    api = AssignApi(before=[_group("g-1"), _group("g-2")])
    error, post = _assign(
        service, api, _response(201, _created_group()), "p", **_ASSIGN
    )

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "multiple_active_groups"
    post.assert_not_called()


def test_assign_ignores_removed_groups_and_creates(service):
    api = AssignApi(before=[_group("old", deleted_at="2026-01-02T00:00:00")])
    result, post = _assign(
        service, api, _response(201, _created_group()), "p", **_ASSIGN
    )

    assert result.outcome == "created"
    assert isinstance(result.group, ProjectBudgetGroup)
    assert result.group.group_id == "new"
    assert post.call_count == 1
    # existence check and one list read before the POST, nothing after it
    assert len(api.group_calls()) == 1


def test_assign_409_is_already_has_budget_with_no_read_after_it(service):
    api = AssignApi()
    response = _response(409)
    error, post = _assign(
        service,
        api,
        requests.exceptions.HTTPError("409", response=response),
        "p",
        **_ASSIGN,
    )

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "already_has_budget"
    assert isinstance(error.cause, requests.exceptions.HTTPError)
    assert post.call_count == 1
    assert len(api.group_calls()) == 1  # only the pre-create read


def test_assign_409_raised_by_the_http_layer_is_detected_from_the_response(service):
    api = AssignApi()
    error, post = _assign(service, api, _response(409), "p", **_ASSIGN)

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "already_has_budget"
    assert post.call_count == 1


def test_assign_body_carries_pct_per_category_with_remainder_on_platform(service):
    api = AssignApi()
    result, post = _assign(
        service, api, _response(201, _created_group()), "p", 100, "30d", {"cli": 30}
    )

    assert result.outcome == "created"
    body = post.call_args.kwargs["json"]
    assert body == {
        "project_name": "p",
        "name": "p",
        "total_amount": 100,
        "budget_duration": "30d",
        "categories": {"platform": {"pct": 70}, "cli": {"pct": 30}},
    }
    assert post.call_args.kwargs["url"] == _GROUPS
    flat = repr(body)
    assert "max_budget" not in flat and "soft_budget" not in flat


def test_assign_without_a_split_is_all_platform(service):
    api = AssignApi()
    _, post = _assign(service, api, _response(201, _created_group()), "p", **_ASSIGN)

    assert post.call_args.kwargs["json"]["categories"] == {"platform": {"pct": 100}}


def test_assign_name_defaults_to_project_and_description_only_when_given(service):
    api = AssignApi()
    _, post = _assign(service, api, _response(201, _created_group()), "p", **_ASSIGN)
    assert post.call_args.kwargs["json"]["name"] == "p"
    assert "description" not in post.call_args.kwargs["json"]

    api = AssignApi()
    _, post = _assign(
        service,
        api,
        _response(201, _created_group()),
        "p",
        **_ASSIGN,
        name="Q1",
        description="why",
    )
    body = post.call_args.kwargs["json"]
    assert body["name"] == "Q1"
    assert body["description"] == "why"


def _lost(service, after=None, read_error=None, create_error=None):
    api = AssignApi(after=after, read_error=read_error)
    create_error = create_error or requests.exceptions.Timeout("timed out")
    error, post = _assign(service, api, create_error, "p", 100, "30d", {"cli": 30})
    # never retried: exactly one POST, and one list read after it
    assert post.call_count == 1
    assert len(api.group_calls()) == 2
    return error, create_error


@pytest.mark.parametrize(
    "create_error",
    [
        requests.exceptions.Timeout("timed out"),
        requests.exceptions.ConnectionError("reset"),
        requests.exceptions.HTTPError("502", response=_response(502)),
    ],
)
def test_lost_response_with_a_matching_active_group_is_created_response_lost(
    service, create_error
):
    result, _ = _lost(service, after=[_created_group()], create_error=create_error)

    assert result.outcome == "created_response_lost"
    assert result.group.group_id == "new"


def test_a_timed_out_post_gives_one_post_and_one_read(service):
    api = AssignApi(after=[_created_group()])
    result, post = _assign(
        service,
        api,
        requests.exceptions.Timeout("timed out"),
        "p",
        100,
        "30d",
        {"cli": 30},
    )

    assert result.outcome == "created_response_lost"
    assert post.call_count == 1
    assert len(api.group_calls()) == 2


def test_lost_response_with_no_active_group_is_not_found_at_read_time(service):
    error, create_error = _lost(
        service, after=[_group("old", deleted_at="2026-01-02T00:00:00")]
    )

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "not_found_at_read_time"
    assert "may still land" in str(error)
    assert "p" in str(error)
    assert error.cause is create_error


@pytest.mark.parametrize(
    "override",
    [
        dict(name="other"),
        dict(total_amount=250.0),
        dict(budget_duration="7d"),
        dict(
            categories=[
                _category("n-platform", "platform"),
                _category("n-cli", "cli"),
                _category("n-premium", "premium_models"),
            ]
        ),
    ],
)
def test_lost_response_with_a_different_active_group_is_different_budget_exists(
    service, override
):
    result, _ = _lost(service, after=[_created_group(**override)])

    assert result.outcome == "different_budget_exists"
    assert result.group.group_id == "new"


def test_lost_response_and_failing_read_is_outcome_unknown_with_both_errors(service):
    read_error = requests.exceptions.ConnectionError("down")
    error, create_error = _lost(service, read_error=read_error)

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "outcome_unknown"
    assert "outcome unknown" in str(error)
    assert error.cause is create_error
    assert error.causes == [create_error, read_error]


def test_lost_response_and_http_error_on_read_is_outcome_unknown(service):
    api = AssignApi()

    def get(url, **kwargs):
        if url == _GROUPS and api.posts:
            api.gets.append((url, kwargs.get("params")))
            return _response(500)
        return Api.get(api, url, **kwargs)

    create_error = requests.exceptions.Timeout("timed out")
    with (
        patch("codemie_sdk.utils.http.requests.get", side_effect=get),
        patch(
            "codemie_sdk.utils.http.requests.post",
            side_effect=api.post_with(create_error),
        ) as post,
        pytest.raises(ProjectBudgetError) as caught,
    ):
        service.assign("p", 100, "30d")

    assert caught.value.kind == "outcome_unknown"
    assert isinstance(caught.value.causes[1], requests.exceptions.HTTPError)
    assert post.call_count == 1


def test_multiple_active_groups_after_a_failed_create_is_not_outcome_unknown(service):
    error, create_error = _lost(
        service, after=[_created_group(), _created_group(group_id="other")]
    )

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "multiple_active_groups"
    assert error.cause is create_error


def test_unparseable_201_body_takes_the_lost_response_path(service):
    api = AssignApi(after=[_created_group()])
    result, post = _assign(
        service, api, _response(201, {"unexpected": True}), "p", 100, "30d", {"cli": 30}
    )

    assert result.outcome == "created_response_lost"
    assert post.call_count == 1


def test_create_error_is_kept_as_the_cause_when_the_outcome_is_an_error(service):
    create_error = requests.exceptions.HTTPError(
        "502 Bad Gateway", response=_response(502)
    )
    error, _ = _lost(service, after=[], create_error=create_error)

    assert error.cause is create_error
    assert error.cause.response.status_code == 502


@pytest.mark.parametrize("status", [400, 401, 404, 422])
def test_a_create_refused_with_4xx_propagates_the_platform_error_with_no_read(
    service, status
):
    api = AssignApi(after=[_created_group()])
    refusal = requests.exceptions.HTTPError(str(status), response=_response(status))
    error, post = _assign(service, api, refusal, "p", **_ASSIGN)

    assert error is refusal
    assert error.response.status_code == status
    assert post.call_count == 1
    assert len(api.group_calls()) == 1  # only the pre-create read, none after it


def test_a_create_refused_with_403_is_access_denied_with_no_read(service):
    api = AssignApi(after=[_created_group()])
    refusal = requests.exceptions.HTTPError("403", response=_response(403))
    error, post = _assign(service, api, refusal, "p", **_ASSIGN)

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "access_denied"
    assert error.status == 403
    assert error.cause is refusal
    assert post.call_count == 1
    assert len(api.group_calls()) == 1  # only the pre-create read, none after it


def test_assign_remove_assign_again_then_get_budget_returns_the_new_group(service):
    api = Api(groups=[])
    first = _created_group(group_id="g-1")
    second = _created_group(group_id="g-2")
    queue = [first, second]

    def post(url, **kwargs):
        group = queue.pop(0)
        api.groups = [*api.groups, group]
        return _response(201, group)

    def delete(url, **kwargs):
        # the platform keeps the removed group in the list, with deleted_at set
        api.groups = [{**g, "deleted_at": "2026-02-01T00:00:00"} for g in api.groups]
        return _response(204)

    with (
        _patched(api),
        patch("codemie_sdk.utils.http.requests.post", side_effect=post),
        patch("codemie_sdk.utils.http.requests.delete", side_effect=delete),
    ):
        assert service.assign("p", **_ASSIGN).group.group_id == "g-1"
        assert service.get_budget("p").group_id == "g-1"
        service.remove("p")
        with pytest.raises(ProjectBudgetError) as no_budget:
            service.get_budget("p")
        again = service.assign("p", **_ASSIGN)
        read = service.get_budget("p")

    assert no_budget.value.kind == "no_budget"
    assert again.outcome == "created"
    assert again.group.group_id == "g-2"
    assert read.group_id == "g-2"  # the removed group is ignored
    assert len(api.groups) == 2


_ACTIONS = ["reset", "rebalance"]
_ANSWERED = _group(
    "live",
    categories=[_category("live-b1", "platform"), _category("live-b2", "cli")],
)


class ActionApi(Api):
    """Api for reset and rebalance: records POSTs, can fail the member read of a budget."""

    def __init__(self, member_errors=None, **kwargs):
        super().__init__(**kwargs)
        self.member_errors = member_errors or {}
        self.posts: list[tuple[str, dict]] = []

    def get(self, url, **kwargs):
        if url.endswith("/members"):
            budget_id = url.split("/project-budgets/")[1].removesuffix("/members")
            self.gets.append((url, kwargs.get("params")))
            if budget_id in self.member_errors:
                raise self.member_errors[budget_id]
            return _response(200, {"data": self.members.get(budget_id, [])})
        return super().get(url, **kwargs)

    def post_with(self, outcome):
        def post(url, **kwargs):
            self.posts.append((url, kwargs))
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        return post

    def member_urls(self):
        return [url for url, _ in self.gets if url.endswith("/members")]


def _act(service, api, action, outcome, name="p"):
    """Run reset or rebalance with HTTP patched; returns (result_or_error, post_mock)."""
    with (
        _patched(api),
        patch(
            "codemie_sdk.utils.http.requests.post", side_effect=api.post_with(outcome)
        ) as post,
    ):
        try:
            return getattr(service, action)(name), post
        except Exception as error:  # noqa: BLE001 - the tests inspect the error
            return error, post


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_posts_to_the_encoded_group_id_without_a_body_and_returns_group_and_members(
    service, action
):
    api = ActionApi(
        groups=[_group("g/1 a?b#c")],
        members={
            "live-b1": [_member("u1", "live-b1")],
            "live-b2": [_member("u2", "live-b2")],
        },
    )
    result, post = _act(service, api, action, _response(200, _ANSWERED))

    assert isinstance(result, ProjectBudgetActionResult)
    assert isinstance(result.group, ProjectBudgetGroup)
    assert result.group.group_id == "live"
    assert [m.user_id for m in result.members] == ["u1", "u2"]
    assert result.failed_members == []
    assert result.members_error is None
    assert post.call_count == 1
    url, kwargs = api.posts[0]
    assert url == f"{_GROUPS}/g%2F1%20a%3Fb%23c/{action}"
    assert kwargs.get("json") is None
    assert kwargs.get("data") is None


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_member_reads_use_the_response_group_budget_ids_in_order(
    service, action
):
    # the group before the POST has other budget ids than the group the POST answers with
    api = ActionApi(
        groups=[
            _group(
                "g-1",
                categories=[
                    _category("old-b1", "platform"),
                    _category("old-b2", "cli"),
                ],
            )
        ],
    )
    result, _ = _act(service, api, action, _response(200, _ANSWERED))

    assert result.members == []
    assert api.member_urls() == [
        f"{_API}/v1/admin/project-budgets/live-b1/members",
        f"{_API}/v1/admin/project-budgets/live-b2/members",
    ]


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_lists_failed_members_without_raising(service, action):
    api = ActionApi(
        members={
            "live-b1": [_member("u1", "live-b1")],
            "live-b2": [_member("u2", "live-b2", sync_status="FAILED")],
        }
    )
    result, _ = _act(service, api, action, _response(200, _ANSWERED))

    assert [m.user_id for m in result.members] == ["u1", "u2"]
    assert [m.user_id for m in result.failed_members] == ["u2"]
    assert result.members_error is None


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_applied_but_member_read_raises_returns_the_group_and_members_error(
    service, action
):
    # the action is already applied on the platform: a failing member read must not raise
    read_error = requests.exceptions.HTTPError("500 error", response=_response(500))
    api = ActionApi(
        members={"live-b1": [_member("u1", "live-b1")]},
        member_errors={"live-b2": read_error},
    )
    result, post = _act(service, api, action, _response(200, _ANSWERED))

    assert isinstance(result, ProjectBudgetActionResult)
    assert result.group.group_id == "live"
    # rows already read from earlier categories are discarded
    assert result.members == []
    assert result.failed_members == []
    assert result.members_error is read_error
    assert post.call_count == 1


@pytest.mark.parametrize("action", _ACTIONS)
@pytest.mark.parametrize("body", [{"unexpected": True}, {}])
def test_action_unreadable_post_body_is_outcome_unknown_with_the_cause(
    service, action, body
):
    # the POST succeeded, so the action may be applied: no raw ValidationError, no retry
    api = ActionApi()
    error, post = _act(service, api, action, _response(200, body))

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "outcome_unknown"
    assert error.project == "p"
    assert isinstance(error.cause, ValidationError)
    assert "may have been applied" in str(error)
    assert post.call_count == 1
    assert api.member_urls() == []


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_first_failing_member_read_stops_the_loop(service, action):
    read_error = requests.exceptions.ConnectionError("down")
    api = ActionApi(member_errors={"live-b1": read_error})
    result, _ = _act(service, api, action, _response(200, _ANSWERED))

    assert result.members_error is read_error
    assert api.member_urls() == [f"{_API}/v1/admin/project-budgets/live-b1/members"]


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_without_a_budget_is_no_budget_and_makes_no_post(service, action):
    api = ActionApi(groups=[_group("old", deleted_at="2026-01-01T00:00:00")])
    error, post = _act(service, api, action, _response(200, _ANSWERED))

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "no_budget"
    assert error.project == "p"
    assert post.call_count == 0
    assert api.member_urls() == []


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_post_403_is_access_denied_with_no_member_read(service, action):
    post_error = requests.exceptions.HTTPError("403 Forbidden", response=_response(403))
    api = ActionApi()
    error, post = _act(service, api, action, post_error)

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "access_denied"
    assert error.status == 403
    assert error.cause is post_error
    assert post.call_count == 1
    assert api.member_urls() == []


@pytest.mark.parametrize("action", _ACTIONS)
@pytest.mark.parametrize(
    "post_error",
    [requests.exceptions.Timeout("slow"), requests.exceptions.ConnectionError("down")],
)
def test_action_timeout_or_connection_error_propagates_without_retry(
    service, action, post_error
):
    api = ActionApi()
    error, post = _act(service, api, action, post_error)

    assert error is post_error
    assert post.call_count == 1
    assert api.member_urls() == []


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_unknown_project_is_project_not_found_and_makes_no_post(service, action):
    api = ActionApi(detail=404)
    error, post = _act(service, api, action, _response(200, _ANSWERED))

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "project_not_found"
    assert post.call_count == 0
    assert api.group_calls() == []


@pytest.mark.parametrize("action", _ACTIONS)
@pytest.mark.parametrize("name", ["", "   ", None])
def test_action_blank_project_is_invalid_request_with_zero_calls(service, action, name):
    api = ActionApi()
    error, post = _act(service, api, action, _response(200, _ANSWERED), name=name)

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "invalid_request"
    assert api.gets == []
    assert post.call_count == 0


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_two_active_groups_is_multiple_active_groups_and_makes_no_post(
    service, action
):
    api = ActionApi(groups=[_group("a"), _group("b")])
    error, post = _act(service, api, action, _response(200, _ANSWERED))

    assert isinstance(error, ProjectBudgetError)
    assert error.kind == "multiple_active_groups"
    assert post.call_count == 0


@pytest.mark.parametrize("action", _ACTIONS)
def test_action_encodes_the_project_name_in_the_detail_read(service, action):
    api = ActionApi(members={})
    _act(service, api, action, _response(200, _ANSWERED), name="a/b?c#d")

    detail_url = next(url for url, _ in api.gets if "/v1/projects/" in url)
    assert detail_url == f"{_API}/v1/projects/a%2Fb%3Fc%23d"
