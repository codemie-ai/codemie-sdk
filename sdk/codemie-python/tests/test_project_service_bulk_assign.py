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

"""Unit tests for ProjectService.bulk_assign_users_to_project payload and result."""

from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.models.project import BulkAssignmentUserItem
from codemie_sdk.services.project import ProjectService

_RESPONSE = {
    "message": "Bulk assignment completed: 1 users processed",
    "project_name": "p",
    "total": 1,
    "results": [
        {
            "user_id": "u1",
            "action": "assigned",
            "is_project_admin": False,
            "is_default": True,
        }
    ],
}


@pytest.fixture
def service():
    return ProjectService("https://api.example.com", "token")


def _post(service, **kwargs):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = _RESPONSE
    with patch(
        "codemie_sdk.utils.http.requests.post", return_value=response
    ) as post_req:
        result = service.bulk_assign_users_to_project(
            "p",
            [BulkAssignmentUserItem(user_id="u1", is_project_admin=False)],
            **kwargs,
        )
    return post_req.call_args.kwargs["json"], result


def test_bulk_assign_omits_set_as_default_by_default(service):
    sent, _ = _post(service)

    assert sent == {"users": [{"user_id": "u1", "is_project_admin": False}]}


def test_bulk_assign_sends_set_as_default_when_true(service):
    sent, _ = _post(service, set_as_default=True)

    assert sent["set_as_default"] is True
    assert sent["users"] == [{"user_id": "u1", "is_project_admin": False}]


def test_bulk_assign_result_carries_is_default(service):
    _, result = _post(service, set_as_default=True)

    assert result.results[0].is_default is True
