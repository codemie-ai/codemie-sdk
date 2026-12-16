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

"""Raw group methods: argument checks and request bodies, without any typed-call translation."""

from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.services.project_budget_groups import ProjectBudgetGroupsService

_API = "https://api.example.com"


@pytest.fixture
def service() -> ProjectBudgetGroupsService:
    return ProjectBudgetGroupsService(_API, "token")


def _ok() -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.content = b"{}"
    response.json.return_value = {"group_id": "g-1"}
    return response


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.list_by_project(""),
        lambda s: s.get(""),
        lambda s: s.update("", {"cli": 30}),
        lambda s: s.update("g-1", {}),
        lambda s: s._update_raw("", {"x": 1}),
        lambda s: s.create("", "n", 100.0, "30d", {"platform": 100}),
        lambda s: s.create("p", "n", 100.0, "30d", {}),
        lambda s: s.delete(""),
    ],
)
def test_blank_arguments_are_rejected_with_zero_http_calls(service, call):
    get, put, post, delete = (MagicMock(), MagicMock(), MagicMock(), MagicMock())
    with (
        patch("codemie_sdk.utils.http.requests.get", get),
        patch("codemie_sdk.utils.http.requests.put", put),
        patch("codemie_sdk.utils.http.requests.post", post),
        patch("codemie_sdk.utils.http.requests.delete", delete),
    ):
        with pytest.raises(ValueError):
            call(service)
    assert not (get.called or put.called or post.called or delete.called)


def test_update_sends_the_categories_as_percentages(service):
    with patch("codemie_sdk.utils.http.requests.put", return_value=_ok()) as put:
        service.update("g-1", {"cli": 30})
    assert put.call_args.kwargs["json"] == {"categories": {"cli": {"pct": 30}}}


def test_update_returns_a_body_with_a_data_key_as_received(service):
    body = {"data": {"group_id": "inner"}, "group_id": "g-1"}
    response = _ok()
    response.json.return_value = body
    with patch("codemie_sdk.utils.http.requests.put", return_value=response):
        result = service.update("g-1", {"cli": 30})
    assert result == body


def test_update_raw_sends_the_given_body(service):
    with patch("codemie_sdk.utils.http.requests.put", return_value=_ok()) as put:
        service._update_raw("g-1", {"name": "renamed"})
    assert put.call_args.kwargs["json"] == {"name": "renamed"}


def test_create_sends_the_group_body_with_percentages(service):
    with patch("codemie_sdk.utils.http.requests.post", return_value=_ok()) as post:
        service.create("p", "n", 100.0, "30d", {"platform": 100})
    body = post.call_args.kwargs["json"]
    assert body == {
        "project_name": "p",
        "name": "n",
        "total_amount": 100.0,
        "budget_duration": "30d",
        "categories": {"platform": {"pct": 100}},
    }


def test_get_returns_the_group_body(service):
    with patch("codemie_sdk.utils.http.requests.get", return_value=_ok()) as get:
        assert service.get("g-1") == {"group_id": "g-1"}
    assert get.call_args.kwargs["url"].endswith("/v1/admin/project-budget-groups/g-1")


def test_delete_sends_one_delete_to_the_group(service):
    response = MagicMock()
    response.status_code = 204
    response.content = b""
    with patch(
        "codemie_sdk.utils.http.requests.delete", return_value=response
    ) as delete:
        service.delete("g-1")
    assert delete.call_count == 1
    assert delete.call_args.kwargs["url"].endswith(
        "/v1/admin/project-budget-groups/g-1"
    )
