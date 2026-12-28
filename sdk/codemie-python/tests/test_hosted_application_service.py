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

"""Unit tests for the hosted application service: routes, headers and body shapes."""

import inspect
import json
import logging
from unittest.mock import MagicMock, patch

import pytest
import requests
from pydantic import BaseModel

import codemie_sdk
from codemie_sdk.client.client import CodeMieClient
from codemie_sdk.models import hosted_application as hosted_models
from codemie_sdk.models.hosted_application import (
    HostedApplication,
    HostedApplicationCapabilities,
    HostedApplicationCategory,
    HostedApplicationDeletion,
    HostedApplicationList,
    HostedApplicationShareLink,
    HostedApplicationUploadReceipt,
    HostedApplicationValidationReport,
    HostedApplicationVersion,
    HostedApplicationVersionQueued,
    HostedApplicationVersionStart,
    HostedApplicationWorkspaceSend,
)
from codemie_sdk.exceptions import (
    HostedAppError,
    InvalidRequestError,
    VersionStateError,
)
from codemie_sdk.services.hosted_application import HostedApplicationService

_BASE = "https://api.example.com/v1/hosted-applications"
_APP_ID = "11111111-1111-4111-8111-111111111111"
_VERSION_ID = "22222222-2222-4222-8222-222222222222"
_ETAG = f'"app:{_APP_ID}:3"'
_APP = {
    "id": _APP_ID,
    "name": "demo",
    "description": "demo app",
    "project": "demo-project",
    "shared": False,
    "is_global": False,
    "created_by": {"id": "u-1", "username": "owner", "name": "Owner"},
    "user_abilities": ["read", "write"],
    "etag": _ETAG,
    "revision": 3,
    "unknown_field": "ignored",
}


def _ok_response(body, status: int = 200) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.content = b"{}"
    response.json.return_value = body
    return response


@pytest.fixture
def service() -> HostedApplicationService:
    return HostedApplicationService("https://api.example.com", "token")


def test_capabilities_parses_unavailable_account(service):
    body = {
        "create": False,
        "view": False,
        "disabled_reason": "Applications are not available for this account",
        "launch_policy": None,
        "limits": {},
    }

    with patch("codemie_sdk.utils.http.requests.request") as get:
        get.return_value = _ok_response(body)
        result = service.capabilities()

    assert get.call_args.kwargs["url"] == f"{_BASE}/capabilities"
    assert isinstance(result, HostedApplicationCapabilities)
    assert result.view is False
    assert result.disabled_reason == "Applications are not available for this account"


def test_list_applications_sends_scope_and_skips_unset_filters(service):
    with patch("codemie_sdk.utils.http.requests.request") as get:
        get.return_value = _ok_response({"items": [_APP], "next_cursor": None})
        result = service.list_applications(
            scope="shared", limit=5, created_by=None, status="draft"
        )

    assert get.call_args.kwargs["url"] == _BASE
    assert get.call_args.kwargs["params"] == {
        "scope": "shared",
        "q": "",
        "limit": 5,
        "sort": "updated_desc",
        "status": "draft",
    }
    assert isinstance(result, HostedApplicationList)
    assert result.items[0].id == _APP_ID
    assert result.items[0].created_by.username == "owner"


def test_get_thumbnail_returns_the_raw_response(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response({}, 204)
        result = service.get_thumbnail(_APP_ID)

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "GET"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/thumbnail"
    assert "If-None-Match" not in kwargs["headers"]
    assert result.status_code == 204


def test_get_thumbnail_sends_if_none_match_and_returns_the_304_answer(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response({}, 304)
        request.return_value.content = b""
        result = service.get_thumbnail(_APP_ID, if_none_match='"abc"')

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "GET"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/thumbnail"
    assert kwargs["headers"]["If-None-Match"] == '"abc"'
    assert result.status_code == 304


def test_upload_cover_sends_raw_bytes_with_the_image_type(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        result = service.upload_cover(
            _APP_ID,
            b"png-bytes",
            "image/png",
            _ETAG,
            idempotency_key="request-key-0001",
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "PUT"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/cover"
    assert kwargs["data"] == b"png-bytes"
    assert kwargs["json"] is None
    assert kwargs["headers"]["Content-Type"] == "image/png"
    assert kwargs["headers"]["If-Match"] == _ETAG
    assert kwargs["headers"]["Idempotency-Key"] == "request-key-0001"
    assert isinstance(result, HostedApplication)


def test_remove_cover_deletes_with_if_match(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        result = service.remove_cover(
            _APP_ID, _ETAG, idempotency_key="request-key-0001"
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "DELETE"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/cover"
    assert kwargs["headers"]["If-Match"] == _ETAG
    assert kwargs["headers"]["Idempotency-Key"] == "request-key-0001"
    assert isinstance(result, HostedApplication)


def test_create_application_sends_body_and_idempotency_key(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP, 201)
        result = service.create_application(
            "demo",
            "demo app",
            "demo-project",
            shared=True,
            idempotency_key="request-key-0001",
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "POST"
    assert kwargs["url"] == _BASE
    assert kwargs["json"] == {
        "name": "demo",
        "description": "demo app",
        "project": "demo-project",
        "shared": True,
    }
    assert kwargs["headers"]["Idempotency-Key"] == "request-key-0001"
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert kwargs["headers"]["Authorization"] == "Bearer token"
    assert "If-Match" not in kwargs["headers"]
    assert isinstance(result, HostedApplication)
    assert result.etag == _ETAG


def test_create_application_sends_the_categories_when_given(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP, 201)
        service.create_application(
            "demo", "demo app", "demo-project", categories=["cat-1", "cat-2"]
        )
        service.create_application("demo", "demo app", "demo-project", categories=[])
        service.create_application("demo", "demo app", "demo-project")

    bodies = [call.kwargs["json"] for call in request.call_args_list]
    assert bodies[0]["categories"] == ["cat-1", "cat-2"]
    assert bodies[1]["categories"] == []
    assert "categories" not in bodies[2]


def test_update_application_patches_only_the_given_values(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        result = service.update_application(
            _APP_ID, _ETAG, categories=["cat-1"], idempotency_key="request-key-0001"
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "PATCH"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}"
    assert kwargs["json"] == {"categories": ["cat-1"]}
    assert kwargs["headers"]["If-Match"] == _ETAG
    assert kwargs["headers"]["Idempotency-Key"] == "request-key-0001"
    assert isinstance(result, HostedApplication)


def test_update_application_sends_an_empty_category_list_to_clear_them(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        service.update_application(_APP_ID, _ETAG, name="renamed", categories=[])

    assert request.call_args.kwargs["json"] == {"name": "renamed", "categories": []}


def test_changes_without_a_key_get_a_fresh_key_each_call(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        service.activate(_APP_ID, _VERSION_ID, _ETAG)
        service.activate(_APP_ID, _VERSION_ID, _ETAG)

    keys = [
        call.kwargs["headers"]["Idempotency-Key"] for call in request.call_args_list
    ]
    assert len(set(keys)) == 2


def test_start_version_sends_hints_only_when_given(service):
    body = {
        "version_id": _VERSION_ID,
        "sequence": 1,
        "upload_id": "33333333-3333-4333-8333-333333333333",
        "generation": 1,
        "upload_etag": '"upload:x:1"',
        "version_etag": '"version:x:1"',
        "app_etag": _ETAG,
        "limits": {"byte_size": 12},
    }

    capabilities = {"create": True, "view": True, "limits": {}}
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [_ok_response(capabilities), _ok_response(body, 201)]
        result = service.start_version(
            _APP_ID, "site.zip", "zip", 12, _ETAG, routing_mode="spa_history"
        )

    kwargs = request.call_args.kwargs
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/versions"
    assert kwargs["json"] == {
        "filename": "site.zip",
        "artifact_kind": "zip",
        "byte_size": 12,
        "routing_mode": "spa_history",
    }
    assert kwargs["headers"]["If-Match"] == _ETAG
    assert isinstance(result, HostedApplicationVersionStart)
    assert result.generation == 1


def test_upload_artifact_sends_raw_bytes_with_generation(service):
    body = {
        "upload_id": "33333333-3333-4333-8333-333333333333",
        "generation": 1,
        "state": "stored",
        "received_bytes": 5,
        "sha256": "a" * 64,
        "upload_etag": '"upload:x:2"',
        "version_etag": '"version:x:2"',
    }

    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(body)
        result = service.upload_artifact(
            _APP_ID, _VERSION_ID, b"hello", '"upload:x:1"', 1
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "PUT"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/versions/{_VERSION_ID}/artifact"
    assert kwargs["data"] == b"hello"
    assert kwargs["json"] is None
    assert kwargs["headers"]["Content-Type"] == "application/octet-stream"
    assert kwargs["headers"]["If-Match"] == '"upload:x:1"'
    assert kwargs["headers"]["X-Upload-Generation"] == "1"
    assert isinstance(result, HostedApplicationUploadReceipt)
    assert result.state == "stored"


def test_complete_version_sends_receipt_fields(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(
            {"job_id": "j-1", "state": "queued", "version_etag": '"version:x:3"'}, 202
        )
        result = service.complete_version(
            _APP_ID, _VERSION_ID, "up-1", "b" * 64, 1, '"version:x:2"'
        )

    kwargs = request.call_args.kwargs
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/versions/{_VERSION_ID}/complete"
    assert kwargs["json"] == {"generation": 1, "upload_id": "up-1", "sha256": "b" * 64}
    assert kwargs["headers"]["If-Match"] == '"version:x:2"'
    assert isinstance(result, HostedApplicationVersionQueued)
    assert result.state == "queued"


def test_get_version_and_validation_report_parse(service):
    version = {
        "id": _VERSION_ID,
        "sequence": 2,
        "validation_state": "awaiting_configuration",
        "can_activate": False,
    }
    report = {
        "state": "awaiting_configuration",
        "roots": ["a", "b"],
        "entries": ["a/index.html", "b/index.html"],
        "errors": [],
        "error_code": None,
        "configuration_revision": 1,
        "candidate_manifest_digest": "c" * 64,
    }

    with patch("codemie_sdk.utils.http.requests.request") as get:
        get.return_value = _ok_response(version)
        parsed = service.get_version(_APP_ID, _VERSION_ID)
        get.return_value = _ok_response(report)
        parsed_report = service.get_version_validation(_APP_ID, _VERSION_ID)

    assert isinstance(parsed, HostedApplicationVersion)
    assert parsed.validation_state == "awaiting_configuration"
    assert get.call_args.kwargs["url"].endswith(f"/versions/{_VERSION_ID}/validation")
    assert get.call_args.kwargs["params"] == {"offset": 0, "limit": 100}
    assert isinstance(parsed_report, HostedApplicationValidationReport)
    assert parsed_report.roots == ["a", "b"]


def test_configure_version_uses_put_with_choice(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response({"job_id": "j-2", "state": "queued"}, 202)
        service.configure_version(
            _APP_ID,
            _VERSION_ID,
            "a",
            "a/index.html",
            "static",
            "c" * 64,
            1,
            '"version:x:4"',
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "PUT"
    assert kwargs["url"].endswith(f"/versions/{_VERSION_ID}/configuration")
    assert kwargs["json"] == {
        "site_root": "a",
        "entrypoint_path": "a/index.html",
        "routing_mode": "static",
        "candidate_manifest_digest": "c" * 64,
        "configuration_revision": 1,
    }
    assert kwargs["headers"]["If-Match"] == '"version:x:4"'


@pytest.mark.parametrize(
    ("method_name", "suffix"),
    [
        ("marketplace_publish", "marketplace/publish"),
        ("marketplace_unpublish", "marketplace/unpublish"),
    ],
)
def test_marketplace_calls_post_an_empty_body(service, method_name, suffix):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        getattr(service, method_name)(_APP_ID, _ETAG)

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "POST"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/{suffix}"
    assert kwargs["json"] == {}
    assert kwargs["headers"]["If-Match"] == _ETAG


def test_marketplace_publish_sends_the_categories(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        service.marketplace_publish(
            _APP_ID,
            _ETAG,
            idempotency_key="request-key-0001",
            categories=["cat-1", "cat-2"],
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "POST"
    assert kwargs["url"] == f"{_BASE}/{_APP_ID}/marketplace/publish"
    assert kwargs["json"] == {"categories": ["cat-1", "cat-2"]}
    assert kwargs["headers"]["If-Match"] == _ETAG
    assert kwargs["headers"]["Idempotency-Key"] == "request-key-0001"


def test_marketplace_publish_keeps_its_positional_arguments(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        service.marketplace_publish(_APP_ID, _ETAG, "request-key-0002")

    kwargs = request.call_args.kwargs
    assert kwargs["headers"]["Idempotency-Key"] == "request-key-0002"
    assert kwargs["json"] == {}


def test_application_parses_its_categories(service):
    categories = [{"id": "cat-1", "name": "One"}, {"id": "cat-2", "name": "Two"}]
    with patch("codemie_sdk.utils.http.requests.request") as get:
        get.return_value = _ok_response({**_APP, "categories": categories})
        result = service.get_application(_APP_ID)

    assert result.categories == [
        HostedApplicationCategory(id="cat-1", name="One"),
        HostedApplicationCategory(id="cat-2", name="Two"),
    ]


def test_application_without_categories_has_an_empty_list():
    assert HostedApplication.model_validate(_APP).categories == []


def test_activate_and_select_version_send_the_version(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        service.activate(_APP_ID, _VERSION_ID, _ETAG)
        activate_call = request.call_args
        service.select_version(_APP_ID, _VERSION_ID, _ETAG)
        select_call = request.call_args

    assert activate_call.kwargs["url"] == f"{_BASE}/{_APP_ID}/activate"
    assert select_call.kwargs["url"] == f"{_BASE}/{_APP_ID}/select-version"
    assert activate_call.kwargs["json"] == {"version_id": _VERSION_ID}
    assert select_call.kwargs["json"] == {"version_id": _VERSION_ID}


def test_share_and_unshare_send_user_ids_with_the_right_verbs(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [
            _ok_response({"shared_with": [{"id": "u-2"}]}),
            _ok_response({"shared_with": []}),
        ]
        shared = service.share_with_users(_APP_ID, ["u-2"])
        unshared = service.unshare(_APP_ID, ["u-2"])
    post, delete = request.call_args_list

    assert post.kwargs["method"] == "POST"
    assert post.kwargs["url"] == f"{_BASE}/{_APP_ID}/share"
    assert post.kwargs["json"] == {"user_ids": ["u-2"]}
    assert delete.kwargs["method"] == "DELETE"
    assert delete.kwargs["url"] == f"{_BASE}/{_APP_ID}/share"
    assert delete.kwargs["json"] == {"user_ids": ["u-2"]}
    assert shared.shared_with == [{"id": "u-2"}]
    assert unshared.shared_with == []


def test_allow_and_stop_download_send_user_ids_with_the_right_verbs(service):
    allowed_entry = {"id": "u-2", "can_download": True}
    stopped_entry = {"id": "u-2", "can_download": False}
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [
            _ok_response({"shared_with": [allowed_entry]}),
            _ok_response({"shared_with": [stopped_entry]}),
        ]
        allowed = service.allow_download(_APP_ID, ["u-2"])
        stopped = service.stop_download(_APP_ID, ["u-2"])
    post, delete = request.call_args_list

    assert post.kwargs["method"] == "POST"
    assert post.kwargs["url"] == f"{_BASE}/{_APP_ID}/download-access"
    assert post.kwargs["json"] == {"user_ids": ["u-2"]}
    assert delete.kwargs["method"] == "DELETE"
    assert delete.kwargs["url"] == f"{_BASE}/{_APP_ID}/download-access"
    assert delete.kwargs["json"] == {"user_ids": ["u-2"]}
    assert allowed.shared_with == [allowed_entry]
    assert stopped.shared_with == [stopped_entry]


@pytest.mark.parametrize("value", [True, False])
def test_application_reads_can_download_live(value):
    app = HostedApplication.model_validate({**_APP, "can_download_live": value})

    assert app.can_download_live is value


def test_application_without_can_download_live_leaves_it_unset():
    assert HostedApplication.model_validate(_APP).can_download_live is None


def test_share_link_calls_and_open_by_token(service):
    link = {"link": {"id": "l-1", "token": "tok", "created_at": "2026-01-01T00:00:00"}}
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [
            _ok_response(link),
            _ok_response({"app_id": _APP_ID}),
            _ok_response({"link": None}),
        ]
        created = service.create_share_link(_APP_ID)
        opened = service.open_share_link("tok")
        revoked = service.delete_share_link(_APP_ID)
    post, open_call, delete = request.call_args_list

    assert post.kwargs["method"] == "POST"
    assert post.kwargs["url"] == f"{_BASE}/{_APP_ID}/share-link"
    assert isinstance(created, HostedApplicationShareLink)
    assert created.link.token == "tok"
    assert open_call.kwargs["method"] == "POST"
    assert open_call.kwargs["url"] == f"{_BASE}/share-links/open"
    assert open_call.kwargs["json"] == {"token": "tok"}
    assert opened.app_id == _APP_ID
    assert delete.kwargs["method"] == "DELETE"
    assert delete.kwargs["url"] == f"{_BASE}/{_APP_ID}/share-link"
    assert revoked.link is None


def test_open_share_link_does_not_log_the_token(service, caplog):
    secret = "share-link-secret-value"
    with (
        caplog.at_level(logging.DEBUG),
        patch("codemie_sdk.utils.http.requests.request") as request,
    ):
        request.return_value = _ok_response({"app_id": _APP_ID})
        service.open_share_link(secret)

    assert secret not in caplog.text


def test_read_calls_route_and_parse(service):
    with patch("codemie_sdk.utils.http.requests.request") as get:
        get.return_value = _ok_response(_APP)
        application = service.get_application(_APP_ID)
        app_call = get.call_args.kwargs

        get.return_value = _ok_response({"items": [], "next_cursor": "c2"})
        versions = service.list_versions(_APP_ID, limit=5, cursor="c1")
        versions_call = get.call_args.kwargs

        get.return_value = _ok_response({"shared_with": [{"id": "u-2"}]})
        shared = service.shared_with(_APP_ID)
        shared_call = get.call_args.kwargs

        get.return_value = _ok_response({"users": [{"id": "u-3"}]})
        users = service.sharable_users(_APP_ID, "ann")
        users_call = get.call_args.kwargs

        get.return_value = _ok_response({"link": None})
        link = service.get_share_link(_APP_ID)
        link_call = get.call_args.kwargs

    assert app_call["url"] == f"{_BASE}/{_APP_ID}"
    assert isinstance(application, HostedApplication)
    assert application.id == _APP_ID
    assert versions_call["url"] == f"{_BASE}/{_APP_ID}/versions"
    assert versions_call["params"] == {"limit": 5, "cursor": "c1"}
    assert versions.next_cursor == "c2"
    assert shared_call["url"] == f"{_BASE}/{_APP_ID}/shared-with"
    assert shared.shared_with == [{"id": "u-2"}]
    assert users_call["url"] == f"{_BASE}/{_APP_ID}/sharable-users"
    assert users_call["params"] == {"q": "ann"}
    assert users.users == [{"id": "u-3"}]
    assert link_call["url"] == f"{_BASE}/{_APP_ID}/share-link"
    assert link.link is None


def test_delete_application_parses_the_accepted_answer(service):
    # The platform answers a delete with 202 and the purge state, not with an empty body.
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response({"state": "purging", "job_id": "j-1"}, 202)
        deletion = service.delete_application(_APP_ID, _ETAG)

    assert request.call_args.kwargs["method"] == "DELETE"
    assert isinstance(deletion, HostedApplicationDeletion)
    assert deletion.state == "purging"


def test_request_returns_the_raw_response_when_asked(service):
    raw = _ok_response({}, 204)
    with patch("codemie_sdk.utils.http.requests.request", return_value=raw):
        result = service._api.request("GET", "/v1/anything", requests.Response)

    assert result is raw


def test_request_logs_the_call_but_not_the_body(service, caplog):
    secret = "body-secret-value"
    with (
        caplog.at_level(logging.DEBUG),
        patch("codemie_sdk.utils.http.requests.request") as request,
    ):
        request.return_value = _ok_response({"app_id": _APP_ID})
        service.open_share_link(secret)

    assert "Making POST request to" in caplog.text
    assert "Successfully processed POST request" in caplog.text
    assert secret not in caplog.text


def test_request_logs_the_failure_and_raises(service, caplog):
    failing = _ok_response({})
    failing.raise_for_status.side_effect = requests.HTTPError("403 Forbidden")
    with (
        caplog.at_level(logging.DEBUG),
        patch("codemie_sdk.utils.http.requests.request", return_value=failing),
        pytest.raises(requests.HTTPError),
    ):
        service.open_share_link("any-token")

    assert "Error during POST request" in caplog.text


def test_secret_fields_stay_out_of_repr_but_remain_readable():
    link = hosted_models.HostedApplicationShareLinkInfo(id="l-1", token="link-secret")
    launch = hosted_models.HostedApplicationLaunch(
        method="POST",
        version_id=_VERSION_ID,
        content_origin="https://v.example.com",
        action="https://v.example.com/_platform/launch",
        ticket="ticket-secret",
    )

    for shown in (repr(link), str(link), repr(launch), str(launch)):
        assert "link-secret" not in shown
        assert "ticket-secret" not in shown
    assert link.token == "link-secret"
    assert launch.ticket == "ticket-secret"


def test_every_hosted_model_is_exported_from_the_package():
    models = {
        name
        for name, value in vars(hosted_models).items()
        if inspect.isclass(value)
        and issubclass(value, BaseModel)
        and value.__module__ == hosted_models.__name__
    }

    assert models
    assert models <= set(codemie_sdk.__all__)
    assert all(hasattr(codemie_sdk, name) for name in models)


def test_launch_sends_purpose_and_optional_fields_only_when_given(service):
    body = {
        "method": "POST",
        "version_id": _VERSION_ID,
        "content_origin": "https://v.example.com",
        "action": "https://v.example.com/_platform/launch",
        "ticket": "t" * 43,
    }
    with patch("codemie_sdk.utils.http.requests.request") as post:
        post.return_value = _ok_response(body)
        result = service.launch(_APP_ID)
        plain = post.call_args.kwargs["json"]
        service.launch(_APP_ID, "owner_preview", version_id=_VERSION_ID, path="/a")

    assert plain == {"purpose": "published_view"}
    assert post.call_args.kwargs["json"] == {
        "purpose": "owner_preview",
        "version_id": _VERSION_ID,
        "path": "/a",
    }
    assert post.call_args.kwargs["url"] == f"{_BASE}/{_APP_ID}/launch"
    assert result.action.endswith("/_platform/launch")


def test_delete_application_and_deletion_status(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [
            _ok_response(
                {"state": "purging", "job_id": "j-3", "application": _APP}, 202
            ),
            _ok_response(
                {"state": "purged", "app_id": _APP_ID, "remaining_prefixes": 0}
            ),
        ]
        deletion = service.delete_application(
            _APP_ID, _ETAG, idempotency_key="request-key-0003"
        )
        status = service.deletion_status(_APP_ID)
    delete, get = request.call_args_list

    assert delete.kwargs["method"] == "DELETE"
    assert delete.kwargs["url"] == f"{_BASE}/{_APP_ID}"
    assert delete.kwargs["headers"]["If-Match"] == _ETAG
    assert isinstance(deletion, HostedApplicationDeletion)
    assert get.kwargs["method"] == "GET"
    assert get.kwargs["url"] == f"{_BASE}/{_APP_ID}/deletion-status"
    assert status.state == "purged"


def test_suspend_and_reinstate_use_the_admin_route(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        service.suspend_application(_APP_ID, "policy review")
        suspend = request.call_args
        service.reinstate_application(_APP_ID, "checked", _ETAG)
        reinstate = request.call_args

    base = f"https://api.example.com/v1/admin/hosted-applications/{_APP_ID}/security"
    assert suspend.kwargs["url"] == f"{base}/suspend"
    assert suspend.kwargs["json"] == {"reason": "policy review"}
    assert "If-Match" not in suspend.kwargs["headers"]
    assert reinstate.kwargs["url"] == f"{base}/reinstate"
    assert reinstate.kwargs["json"] == {"reason": "checked"}
    assert reinstate.kwargs["headers"]["If-Match"] == _ETAG


def test_with_token_returns_a_service_for_another_caller(service):
    other = service.with_token("other-token")

    with patch("codemie_sdk.utils.http.requests.request") as get:
        get.return_value = _ok_response(
            {
                "byte_limit": 10,
                "available_bytes": 10,
                "stored_bytes": 0,
                "reserved_bytes": 0,
            }
        )
        other.usage()

    assert get.call_args.kwargs["headers"]["Authorization"] == "Bearer other-token"
    assert other is not service


def test_client_exposes_the_service():
    with patch("codemie_sdk.client.client.KeycloakCredentials") as credentials:
        credentials.return_value.get_token.return_value = "t"
        client = CodeMieClient(
            auth_server_url="https://auth.example.com",
            auth_realm_name="realm",
            codemie_api_domain="https://api.example.com",
            auth_client_id="id",
            auth_client_secret="secret",
        )

    assert isinstance(client.hosted_applications, HostedApplicationService)


_VERSION_ETAG = f'"version:{_VERSION_ID}:2"'
_UPLOAD_ETAG = f'"upload:{_VERSION_ID}:4"'
_VERSION = {
    "id": _VERSION_ID,
    "sequence": 1,
    "validation_state": "failed",
    "etag": _VERSION_ETAG,
    "can_download": True,
    "upload": {"etag": _UPLOAD_ETAG, "generation": 2},
}
_STARTED = {
    "version_id": _VERSION_ID,
    "sequence": 1,
    "upload_id": "33333333-3333-4333-8333-333333333333",
    "generation": 3,
    "upload_etag": '"upload:x:5"',
    "version_etag": '"version:x:3"',
    "app_etag": _ETAG,
}
_KEY = "request-key-0007"


def _refusal(status: int, code: str) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(
        {"error": {"message": "refused", "details": {"code": code}}}
    ).encode()
    response.url = _BASE
    return response


@pytest.mark.parametrize("name", ["cancel_version", "retry_version"])
def test_cancel_and_retry_post_an_empty_body_with_the_version_etag(service, name):
    route = name.split("_")[0]
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [
            _ok_response(_VERSION),
            _ok_response({"state": "queued", "version_etag": '"version:x:3"'}),
        ]
        result = getattr(service, name)(_APP_ID, _VERSION_ID)
    read, write = request.call_args_list

    assert read.kwargs["method"] == "GET"
    assert write.kwargs["method"] == "POST"
    assert write.kwargs["url"] == f"{_BASE}/{_APP_ID}/versions/{_VERSION_ID}/{route}"
    assert write.kwargs["json"] == {}
    assert write.kwargs["headers"]["If-Match"] == _VERSION_ETAG
    assert write.kwargs["headers"]["Content-Type"] == "application/json"
    assert write.kwargs["headers"]["Idempotency-Key"]
    assert isinstance(result, HostedApplicationVersionQueued)
    assert result.state == "queued"


@pytest.mark.parametrize("name", ["cancel_version", "retry_version"])
def test_cancel_and_retry_use_the_callers_etag_and_key_without_a_read(service, name):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response({"state": "queued"})
        getattr(service, name)(
            _APP_ID, _VERSION_ID, if_match='"v:1"', idempotency_key=_KEY
        )

    assert request.call_count == 1
    headers = request.call_args.kwargs["headers"]
    assert headers["If-Match"] == '"v:1"'
    assert headers["Idempotency-Key"] == _KEY


def test_cancel_maps_an_immutable_version_to_version_state_error(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _refusal(409, "VALIDATION_IMMUTABLE")
        with pytest.raises(VersionStateError):
            service.cancel_version(_APP_ID, _VERSION_ID, if_match='"v:1"')


def test_reset_upload_reads_the_version_and_sends_generation_and_upload_etag(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [_ok_response(_VERSION), _ok_response(_STARTED)]
        result = service.reset_upload(_APP_ID, _VERSION_ID)
    read, write = request.call_args_list

    assert read.kwargs["url"] == f"{_BASE}/{_APP_ID}/versions/{_VERSION_ID}"
    assert write.kwargs["method"] == "POST"
    assert (
        write.kwargs["url"] == f"{_BASE}/{_APP_ID}/versions/{_VERSION_ID}/reset-upload"
    )
    assert write.kwargs["json"] == {"generation": 2}
    assert write.kwargs["headers"]["If-Match"] == _UPLOAD_ETAG
    assert isinstance(result, HostedApplicationVersionStart)
    assert result.generation == 3


def test_reset_upload_with_both_values_sends_no_read(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_STARTED)
        service.reset_upload(
            _APP_ID,
            _VERSION_ID,
            generation=7,
            if_match='"u:1"',
            idempotency_key=_KEY,
        )

    assert request.call_count == 1
    assert request.call_args.kwargs["json"] == {"generation": 7}
    assert request.call_args.kwargs["headers"]["If-Match"] == '"u:1"'
    assert request.call_args.kwargs["headers"]["Idempotency-Key"] == _KEY


def test_reset_upload_fills_only_the_missing_value(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.side_effect = [_ok_response(_VERSION), _ok_response(_STARTED)]
        service.reset_upload(_APP_ID, _VERSION_ID, generation=9)

    assert request.call_args.kwargs["json"] == {"generation": 9}
    assert request.call_args.kwargs["headers"]["If-Match"] == _UPLOAD_ETAG


def test_reset_upload_without_an_upload_sends_no_write(service):
    bare = {**_VERSION, "upload": None}
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(bare)
        with pytest.raises(HostedAppError, match="no upload to reset"):
            service.reset_upload(_APP_ID, _VERSION_ID)

    assert request.call_count == 1
    assert request.call_args.kwargs["method"] == "GET"


def test_reset_upload_rejects_a_malformed_key_before_any_request(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        with pytest.raises(HostedAppError):
            service.reset_upload(_APP_ID, _VERSION_ID, idempotency_key="short")

    request.assert_not_called()


def test_list_applications_sends_the_catalog_filters_and_repeats_lists(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response({"items": []})
        service.list_applications(
            artifact_kind="zip",
            version_state="accepted",
            created_by="Owner Name",
            project=["a", "b"],
            category=["c1", "c2"],
            shared="project",
            status="draft",
        )
        params = request.call_args.kwargs["params"]
        url = requests.Request("GET", _BASE, params=params).prepare().url

    assert url.count("project=") == 2
    assert "project=a&project=b" in url
    assert "category=c1&category=c2" in url
    assert params["artifact_kind"] == "zip"
    assert params["version_state"] == "accepted"
    assert params["created_by"] == "Owner Name"
    assert params["shared"] == "project"
    assert params["status"] == "draft"


def test_list_applications_types_shared_as_a_sharing_mode():
    signature = inspect.signature(HostedApplicationService.list_applications)

    assert signature.parameters["shared"].annotation == (str | None)
    doc = HostedApplicationService.list_applications.__doc__
    assert "private, people or project" in doc
    assert "draft, published or unpublished" in doc
    assert "display name" in doc


@pytest.mark.parametrize(
    ("name", "value"),
    [("shared", True), ("shared", "public"), ("status", "active")],
)
def test_list_applications_refuses_a_value_the_catalog_does_not_know(
    service, name, value
):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        with pytest.raises(InvalidRequestError):
            service.list_applications(**{name: value})

    request.assert_not_called()


@pytest.mark.parametrize("bad_id", ["", ".", ".."])
def test_a_path_id_that_would_leave_its_place_is_refused_before_sending(
    service, bad_id
):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        with pytest.raises(InvalidRequestError):
            service.get_application(bad_id)
        with pytest.raises(InvalidRequestError):
            service.cancel_version(_APP_ID, bad_id, if_match=_ETAG)
        with pytest.raises(InvalidRequestError):
            service.download_original(bad_id)

    request.assert_not_called()


def test_a_path_id_with_dots_among_other_characters_is_kept(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_APP)
        service.get_application("...")

    assert request.call_args.kwargs["url"] == f"{_BASE}/..."


def test_list_applications_drops_unset_filters_and_keeps_extra_ones(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response({"items": []})
        service.list_applications("project", "q", 10, None, "name_asc", other="x")
        params = request.call_args.kwargs["params"]

    assert params == {
        "scope": "project",
        "q": "q",
        "limit": 10,
        "sort": "name_asc",
        "other": "x",
    }


def test_version_model_reads_can_download():
    assert HostedApplicationVersion.model_validate(_VERSION).can_download is True
    bare = {k: v for k, v in _VERSION.items() if k != "can_download"}
    assert HostedApplicationVersion.model_validate(bare).can_download is None


_SEND = {
    "app_id": _APP_ID,
    "name": "demo",
    "version_id": _VERSION_ID,
    "validation_state": "queued",
    "excluded": [".hidden/a.txt"],
    "content_changed": False,
}
_SEND_KEY = "workspace-send-key-0001"


def test_send_workspace_artifact_posts_a_new_application(service):
    new_app = {"name": "demo", "description": "demo app", "project": "demo-project"}

    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_SEND, 201)
        result = service.send_workspace_artifact(
            "chat-1",
            "folder",
            ["site/index.html", "site/app.js"],
            folder="site",
            new_app=new_app,
            idempotency_key=_SEND_KEY,
        )

    kwargs = request.call_args.kwargs
    assert kwargs["method"] == "POST"
    assert kwargs["url"] == f"{_BASE}/workspace-sends"
    assert kwargs["json"] == {
        "conversation_id": "chat-1",
        "mode": "folder",
        "folder": "site",
        "paths": ["site/index.html", "site/app.js"],
        "new_app": new_app,
    }
    assert kwargs["headers"]["Idempotency-Key"] == _SEND_KEY
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert "If-Match" not in kwargs["headers"]
    assert isinstance(result, HostedApplicationWorkspaceSend)
    assert result.app_id == _APP_ID
    assert result.version_id == _VERSION_ID
    assert result.validation_state == "queued"
    assert result.excluded == [".hidden/a.txt"]
    assert result.content_changed is False


def test_send_workspace_artifact_posts_a_new_version_of_an_application(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        request.return_value = _ok_response(_SEND, 201)
        service.send_workspace_artifact(
            "chat-1", "file", ["index.html"], app_id=_APP_ID
        )

    body = request.call_args.kwargs["json"]
    assert body["app_id"] == _APP_ID
    assert "new_app" not in body
    assert body["folder"] == ""
    assert request.call_args.kwargs["headers"]["Idempotency-Key"]


@pytest.mark.parametrize(
    "target",
    [
        {},
        {
            "new_app": {"name": "a", "description": "b", "project": "c"},
            "app_id": _APP_ID,
        },
    ],
    ids=["no-target", "both-targets"],
)
def test_send_workspace_artifact_needs_exactly_one_target(service, target):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        with pytest.raises(InvalidRequestError):
            service.send_workspace_artifact("chat-1", "file", ["a.html"], **target)

    request.assert_not_called()


def test_send_workspace_artifact_refuses_a_malformed_key_before_sending(service):
    with patch("codemie_sdk.utils.http.requests.request") as request:
        with pytest.raises(InvalidRequestError):
            service.send_workspace_artifact(
                "chat-1", "file", ["a.html"], app_id=_APP_ID, idempotency_key="short"
            )

    request.assert_not_called()
