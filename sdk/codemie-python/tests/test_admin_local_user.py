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

"""Unit tests for the user details AdminService.create_local_user returns."""

from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.services.admin import AdminService

_ACCOUNT = {
    "email": "jane@example.com",
    "username": "jane",
    "password": "example-password",
}
_MINIMAL_USER = {"id": "user-1", "email": "jane@example.com", "username": "jane"}
_FULL_USER = {
    **_MINIMAL_USER,
    "name": "Jane Doe",
    "picture": "https://example.com/jane.png",
    "user_type": "regular",
    "is_active": True,
    "is_admin": True,
    "is_maintainer": False,
    "is_auditor": True,
    "auth_source": "local",
    "email_verified": True,
    "last_login_at": "2026-10-14T08:00:00",
    "projects": [
        {
            "name": "jane@example.com",
            "display_name": "Jane",
            "is_project_admin": False,
            "is_default": True,
        }
    ],
    "project_limit": 3,
    "knowledge_bases": ["kb-1"],
    "date": "2026-10-13T14:55:14.229513",
    "update_date": "2026-10-13T15:00:00",
    "deleted_at": "2026-10-15T09:00:00",
}


def _create_user(answer: dict):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = answer
    with patch("codemie_sdk.utils.http.requests.post", return_value=response) as post:
        created = AdminService("https://api.example.com", "token").create_local_user(
            **_ACCOUNT, is_admin=True
        )
    assert post.call_args.kwargs["url"].endswith("/v1/admin/users")
    assert post.call_args.kwargs["json"]["is_admin"] is True
    return created


def test_create_local_user_returns_every_field_of_the_answer():
    assert _create_user(_FULL_USER).model_dump() == _FULL_USER


def test_create_local_user_parses_an_answer_with_only_the_identity_fields():
    created = _create_user(_MINIMAL_USER)

    assert created.model_dump(exclude_unset=True) == _MINIMAL_USER
    assert created.projects == []
    assert created.knowledge_bases == []


@pytest.mark.parametrize(
    "flag",
    ["is_active", "is_admin", "is_maintainer", "is_auditor", "email_verified"],
)
def test_a_flag_missing_from_the_answer_is_none_and_not_false(flag):
    assert getattr(_create_user(_MINIMAL_USER), flag) is None
    assert getattr(_create_user({**_MINIMAL_USER, flag: False}), flag) is False
