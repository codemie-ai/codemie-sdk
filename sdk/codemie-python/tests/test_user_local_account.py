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

"""Unit tests for the local sign-up and own profile update service calls."""

from unittest.mock import MagicMock, patch

import pytest

from codemie_sdk.services.user import UserService

_EMAIL = "jane@example.com"
_ACCOUNT = {"email": _EMAIL, "username": "jane", "password": "example-password"}
_USER = {
    "id": "user-1",
    "username": "jane",
    "email": _EMAIL,
    "is_active": True,
    "is_admin": False,
}


def _ok(body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = body
    return response


@pytest.fixture
def service():
    return UserService("https://api.example.com", "token")


class TestRegisterLocalAccount:
    def test_posts_the_account_without_authorization(self, service):
        with patch("codemie_sdk.utils.http.requests.post") as post:
            post.return_value = _ok({"access_token": "jwt", "user": _USER})
            result = service.register_local_account(**_ACCOUNT)

        assert post.call_args.kwargs["url"].endswith("/v1/local-auth/register")
        assert post.call_args.kwargs["json"] == _ACCOUNT
        assert "Authorization" not in post.call_args.kwargs["headers"]
        assert result.access_token == "jwt"
        assert result.user.email == _EMAIL
        assert result.message is None

    def test_sends_the_name_when_given(self, service):
        with patch("codemie_sdk.utils.http.requests.post") as post:
            post.return_value = _ok({"access_token": "jwt", "user": _USER})
            service.register_local_account(**_ACCOUNT, name="Jane Doe")

        assert post.call_args.kwargs["json"] == {**_ACCOUNT, "name": "Jane Doe"}

    def test_returns_only_the_message_when_email_verification_is_on(self, service):
        with patch("codemie_sdk.utils.http.requests.post") as post:
            post.return_value = _ok({"message": "Check your email"})
            result = service.register_local_account(**_ACCOUNT)

        assert result.message == "Check your email"
        assert result.access_token is None
        assert result.user is None


class TestUpdateProfile:
    def test_puts_only_the_given_fields_and_returns_the_profile(self, service):
        with patch("codemie_sdk.utils.http.requests.put") as put:
            put.return_value = _ok(
                {
                    "user_id": "user-1",
                    "name": "Jane",
                    "username": "jane",
                    "email": "new@example.com",
                    "is_admin": False,
                    "projects": [{"name": "new@example.com"}],
                }
            )
            result = service.update_profile(email="new@example.com")

        assert put.call_args.kwargs["url"].endswith("/v1/user/profile")
        assert put.call_args.kwargs["json"] == {"email": "new@example.com"}
        assert result.user_id == "user-1"
        assert result.email == "new@example.com"
        assert [project.name for project in result.projects] == ["new@example.com"]
