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

"""Unit tests for ProjectService.set_default_for_members request and result."""

from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.services.project import ProjectService


@pytest.fixture
def service():
    return ProjectService("https://api.example.com", "token")


def _post(service, user_ids):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"project": "p", "updated": len(user_ids)}
    with patch(
        "codemie_sdk.utils.http.requests.post", return_value=response
    ) as post_req:
        result = service.set_default_for_members("p", user_ids)
    return post_req, result


def test_set_default_for_members_posts_user_ids(service):
    post_req, _ = _post(service, ["u1", "u2"])

    assert post_req.call_args.kwargs["url"].endswith(
        "/v1/projects/p/assignments/default"
    )
    assert post_req.call_args.kwargs["json"] == {"user_ids": ["u1", "u2"]}


def test_set_default_for_members_returns_project_and_count(service):
    _, result = _post(service, ["u1", "u2"])

    assert result.project == "p"
    assert result.updated == 2


def test_set_default_for_members_does_not_limit_list_size(service):
    post_req, _ = _post(service, [f"u{i}" for i in range(101)])

    assert len(post_req.call_args.kwargs["json"]["user_ids"]) == 101
