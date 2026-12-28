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

"""Unit tests for the typed hosted errors and the one request path of the hosted service.

Covers the error mapping, the headers of a write (Idempotency-Key, an If-Match read from the
item when the caller gives none, the Content-Type and the client marker) and the errors raised
before anything is sent.
"""

import inspect
import json
from unittest.mock import patch
from uuid import UUID

import pytest
import requests

import codemie_sdk
from codemie_sdk import exceptions as sdk_exceptions
from codemie_sdk.client.client import CodeMieClient
from codemie_sdk.exceptions import (
    AccountNotSupportedError,
    ApiError,
    AuthenticationRequiredError,
    FeatureDisabledError,
    HostedAppError,
    HostedAppNotFoundError,
    IdempotencyConflictError,
    InvalidRequestError,
    NoLiveVersionError,
    NotFoundError,
    NotManagerError,
    OriginalMissingError,
    RequestRejectedError,
    RevisionConflictError,
    RevisionRequiredError,
    ServiceBusyError,
    ServiceUnavailableError,
    UnsupportedArtifactError,
    UploadTooLargeError,
    ValidationTimeoutError,
    VersionNotDownloadableError,
    VersionStateError,
    hosted_error_from,
)
from codemie_sdk.services.hosted_application import HostedApplicationService

_REQUEST = "codemie_sdk.utils.http.requests.request"
_HOST = "https://your-codemie-host.example.com"
_BASE = f"{_HOST}/v1/hosted-applications"
_APP_ID = "11111111-1111-4111-8111-111111111111"
_VERSION_ID = "22222222-2222-4222-8222-222222222222"
_APP_ETAG = f'"app:{_APP_ID}:3"'
_VERSION_ETAG = f'"version:{_VERSION_ID}:2"'
_KEY = "request-key-0001"
_MARKER = "codemie-cli/1.0 hosted-apps"
_APP = {
    "id": _APP_ID,
    "name": "demo",
    "user_abilities": ["read", "write"],
    "etag": _APP_ETAG,
    "revision": 3,
}
_READER_APP = {key: value for key, value in _APP.items() if key != "etag"}
_VERSION = {
    "id": _VERSION_ID,
    "sequence": 1,
    "validation_state": "awaiting_configuration",
    "etag": _VERSION_ETAG,
}
_STARTED = {
    "version_id": _VERSION_ID,
    "sequence": 1,
    "upload_id": "33333333-3333-4333-8333-333333333333",
    "generation": 1,
    "upload_etag": '"upload:x:1"',
    "version_etag": '"version:x:1"',
    "app_etag": _APP_ETAG,
}
_QUEUED = {"job_id": "j-1", "state": "queued", "version_etag": '"version:x:3"'}
_DELETION = {"state": "purging", "job_id": "j-1"}
_RECEIPT = {
    "upload_id": "33333333-3333-4333-8333-333333333333",
    "generation": 1,
    "state": "stored",
    "received_bytes": 5,
    "sha256": "a" * 64,
    "upload_etag": '"upload:x:2"',
    "version_etag": '"version:x:2"',
}
_LAUNCH = {
    "method": "POST",
    "version_id": _VERSION_ID,
    "content_origin": "https://content.example.com",
    "action": "https://content.example.com/_platform/launch",
    "ticket": "t" * 43,
}


def _answer(body, status: int = 200, headers: dict | None = None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = b"" if body is None else json.dumps(body).encode()
    response.headers.update(headers or {})
    response.url = _BASE
    return response


def _failure(
    status: int,
    code: str | None = None,
    message: str = "refused",
    headers: dict | None = None,
    **details,
) -> requests.Response:
    if code is not None:
        details = {"code": code, **details}
    return _answer({"error": {"message": message, "details": details}}, status, headers)


def _named(headers: dict, name: str) -> list[str]:
    return [key for key in headers if key.lower() == name.lower()]


@pytest.fixture
def service() -> HostedApplicationService:
    return HostedApplicationService(_HOST, "token")


@pytest.fixture
def marked() -> HostedApplicationService:
    return HostedApplicationService(_HOST, "token", client_marker=_MARKER)


# --- Error contract ---------------------------------------------------------------------------


def test_a_hosted_error_is_an_http_error_and_an_api_error(service):
    with patch(_REQUEST, return_value=_failure(409, "REVISION_CONFLICT", "stale")):
        with pytest.raises(requests.HTTPError) as caught:
            service.update_application(_APP_ID, _APP_ETAG, name="renamed")

    error = caught.value
    assert isinstance(error, ApiError)
    assert isinstance(error, RevisionConflictError)
    assert isinstance(error.response, requests.Response)
    assert error.response.status_code == 409
    assert error.status_code == 409
    assert error.code == "REVISION_CONFLICT"
    assert error.details == {"code": "REVISION_CONFLICT"}
    assert error.body == {
        "error": {"message": "stale", "details": {"code": "REVISION_CONFLICT"}}
    }
    assert str(error) == "stale"


_TABLE = [
    ("REVISION_CONFLICT", 412, RevisionConflictError),
    ("PRECONDITION_REQUIRED", 428, RevisionRequiredError),
    ("IDEMPOTENCY_CONFLICT", 409, IdempotencyConflictError),
    ("IDEMPOTENCY_EXPIRED", 409, IdempotencyConflictError),
    ("INVALID_REQUEST", 422, InvalidRequestError),
    ("INVALID_IDEMPOTENCY_KEY", 422, InvalidRequestError),
    ("FEATURE_DISABLED", 403, FeatureDisabledError),
    ("ACCOUNT_NOT_SUPPORTED", 403, AccountNotSupportedError),
    ("AUTHENTICATION_REQUIRED", 401, AuthenticationRequiredError),
    ("NOT_FOUND", 404, HostedAppNotFoundError),
    ("NO_LIVE_VERSION", 404, NoLiveVersionError),
    ("VERSION_NOT_DOWNLOADABLE", 404, VersionNotDownloadableError),
    ("ORIGINAL_MISSING", 503, OriginalMissingError),
    ("VALIDATION_IMMUTABLE", 409, VersionStateError),
    ("UPLOAD_TOO_LARGE", 413, UploadTooLargeError),
    ("COVER_TOO_LARGE", 413, UploadTooLargeError),
    ("CSRF_REJECTED", 403, RequestRejectedError),
    ("UNSUPPORTED_MEDIA_TYPE", 415, RequestRejectedError),
    ("DOWNLOADS_BUSY", 429, ServiceBusyError),
    ("STORAGE_UNAVAILABLE", 503, ServiceUnavailableError),
    ("CONTENT_UNAVAILABLE", 503, ServiceUnavailableError),
]


@pytest.mark.parametrize(("code", "status", "error_class"), _TABLE)
def test_hosted_error_from_maps_the_error_table(code, status, error_class):
    error = hosted_error_from(_failure(status, code, f"msg {code}"))

    assert type(error) is error_class
    assert error.code == code
    assert error.status_code == status
    assert str(error) == f"msg {code}"


def test_invalid_request_exposes_the_offending_fields():
    error = hosted_error_from(
        _failure(422, "INVALID_REQUEST", fields=[{"name": "project"}])
    )

    assert isinstance(error, InvalidRequestError)
    assert error.fields == [{"name": "project"}]
    assert hosted_error_from(_failure(422, "INVALID_REQUEST")).fields == []


def test_busy_answers_carry_the_retry_after_seconds():
    busy = hosted_error_from(
        _failure(429, "DOWNLOADS_BUSY", headers={"Retry-After": "5"})
    )
    bare_429 = hosted_error_from(_answer(None, 429))

    assert isinstance(busy, ServiceBusyError)
    assert busy.retry_after == 5
    assert type(bare_429) is ServiceBusyError
    assert bare_429.retry_after is None


def test_a_503_with_retry_after_is_busy():
    error = hosted_error_from(_answer(None, 503, {"Retry-After": "5"}))

    assert type(error) is ServiceBusyError
    assert error.retry_after == 5


@pytest.mark.parametrize(
    "headers",
    [None, {"retry-after": "x"}, {"Retry-After": "soon"}, {"Retry-After": ""}],
)
def test_a_503_without_a_usable_retry_after_is_unavailable_not_busy(headers):
    error = hosted_error_from(_answer(None, 503, headers))

    assert type(error) is ServiceUnavailableError
    assert not isinstance(error, ServiceBusyError)
    assert isinstance(error, HostedAppError)
    assert error.retry_after is None
    assert error.status_code == 503


@pytest.mark.parametrize("code", ["STORAGE_UNAVAILABLE", "CONTENT_UNAVAILABLE"])
def test_a_storage_503_is_busy_only_with_retry_after(code):
    busy = hosted_error_from(_failure(503, code, headers={"Retry-After": "5"}))
    unavailable = hosted_error_from(_failure(503, code))

    assert type(busy) is ServiceBusyError
    assert busy.retry_after == 5
    assert type(unavailable) is ServiceUnavailableError
    assert unavailable.retry_after is None
    assert busy.code == unavailable.code == code


def test_a_missing_original_is_a_server_failure_not_a_not_found():
    error = hosted_error_from(_failure(503, "ORIGINAL_MISSING"))

    assert type(error) is OriginalMissingError
    assert error.status_code == 503
    assert not isinstance(error, NotFoundError)
    assert not isinstance(error, ServiceBusyError)


@pytest.mark.parametrize(
    "code",
    [
        "UPLOAD_CONCURRENCY_LIMIT",
        "VALIDATION_CONCURRENCY_LIMIT",
        "QUOTA_EXCEEDED",
        "VERSION_LIMIT",
        "UPLOAD_EXPIRED",
    ],
)
def test_per_creator_limit_codes_stay_a_plain_hosted_error(code):
    error = hosted_error_from(_failure(409, code))

    assert type(error) is HostedAppError
    assert error.code == code


def test_a_bare_404_is_not_found_and_keeps_the_text_body():
    response = _answer(None, 404)
    response._content = b"<html>gone</html>"

    error = hosted_error_from(response)

    assert type(error) is HostedAppNotFoundError
    assert isinstance(error, NotFoundError)
    assert error.code is None
    assert error.body == "<html>gone</html>"
    assert "404" in str(error)


def test_an_unknown_code_is_a_hosted_error_with_its_code():
    error = hosted_error_from(_failure(400, "SOMETHING_NEW"))

    assert type(error) is HostedAppError
    assert error.code == "SOMETHING_NEW"


def test_hosted_error_from_copies_the_request_context():
    error = hosted_error_from(
        _failure(412, "REVISION_CONFLICT"), idempotency_key=_KEY, if_match=_APP_ETAG
    )

    assert error.idempotency_key == _KEY
    assert error.if_match == _APP_ETAG
    assert error.upload_handle is None


def test_local_errors_need_no_response():
    local = [
        UnsupportedArtifactError("bad type"),
        UploadTooLargeError("too big"),
        ValidationTimeoutError("too slow"),
        NotManagerError("not a manager"),
        HostedAppError("no limits", code="LIMITS_UNAVAILABLE"),
        InvalidRequestError("bad key", code="INVALID_IDEMPOTENCY_KEY"),
    ]

    for error in local:
        assert isinstance(error, HostedAppError)
        assert isinstance(error, requests.HTTPError)
        assert error.response is None
        assert error.status_code is None
    assert str(local[0]) == "bad type"
    assert local[4].code == "LIMITS_UNAVAILABLE"
    assert local[5].code == "INVALID_IDEMPOTENCY_KEY"
    assert local[5].fields == []
    assert isinstance(local[3], HostedAppNotFoundError)
    assert isinstance(local[3], NotFoundError)
    assert issubclass(VersionNotDownloadableError, HostedAppNotFoundError)
    assert issubclass(NoLiveVersionError, HostedAppNotFoundError)
    assert not issubclass(OriginalMissingError, HostedAppNotFoundError)


def test_share_with_users_raises_feature_disabled(service):
    with patch(_REQUEST, return_value=_failure(403, "FEATURE_DISABLED")):
        with pytest.raises(FeatureDisabledError) as caught:
            service.share_with_users(_APP_ID, ["u-2"])

    assert caught.value.response.status_code == 403


_EVERY_KIND_OF_CALL = {
    "thumbnail": lambda s: s.get_thumbnail(_APP_ID),
    "conditional_thumbnail": lambda s: s.get_thumbnail(
        _APP_ID, if_none_match='"cover:1"'
    ),
    "upload_cover": lambda s: s.upload_cover(
        _APP_ID, b"png-bytes", "image/png", _APP_ETAG
    ),
    "remove_cover": lambda s: s.remove_cover(_APP_ID, _APP_ETAG),
    "capabilities": lambda s: s.capabilities(),
    "deletion_status": lambda s: s.deletion_status(_APP_ID),
    "launch": lambda s: s.launch(_APP_ID),
    "create_share_link": lambda s: s.create_share_link(_APP_ID),
    "delete_share_link": lambda s: s.delete_share_link(_APP_ID),
    "open_share_link": lambda s: s.open_share_link("share-token"),
    "marketplace_publish": lambda s: s.marketplace_publish(_APP_ID, _APP_ETAG),
    "suspend_application": lambda s: s.suspend_application(_APP_ID, "policy"),
    "upload_artifact": lambda s: s.upload_artifact(
        _APP_ID, _VERSION_ID, b"x", '"upload:x:1"', 1
    ),
}


@pytest.mark.parametrize("name", sorted(_EVERY_KIND_OF_CALL))
def test_every_hosted_call_raises_the_typed_family(service, name):
    with patch(_REQUEST, return_value=_failure(404, "NOT_FOUND")):
        with pytest.raises(HostedAppNotFoundError):
            _EVERY_KIND_OF_CALL[name](service)


def test_the_hosted_errors_are_exported_from_the_package():
    names = {
        name
        for name, value in vars(sdk_exceptions).items()
        if inspect.isclass(value) and issubclass(value, HostedAppError)
    } | {"hosted_error_from"}

    assert len(names) == 21
    assert names <= set(codemie_sdk.__all__)
    assert all(getattr(codemie_sdk, n) is getattr(sdk_exceptions, n) for n in names)


# --- Writes -----------------------------------------------------------------------------------

_APP_WRITES = {
    "update_application": (
        lambda s, **kw: s.update_application(_APP_ID, name="renamed", **kw),
        "PATCH",
        _APP,
    ),
    "delete_application": (
        lambda s, **kw: s.delete_application(_APP_ID, **kw),
        "DELETE",
        _DELETION,
    ),
    "start_version": (
        lambda s, **kw: s.start_version(_APP_ID, "site.zip", "zip", 12, **kw),
        "POST",
        _STARTED,
    ),
    "activate": (
        lambda s, **kw: s.activate(_APP_ID, _VERSION_ID, **kw),
        "POST",
        _APP,
    ),
    "select_version": (
        lambda s, **kw: s.select_version(_APP_ID, _VERSION_ID, **kw),
        "POST",
        _APP,
    ),
}
_CAPABILITIES = {
    "create": True,
    "view": True,
    "disabled_reason": None,
    "launch_policy": None,
    "limits": {},
}


def _capabilities_first(name: str) -> list[requests.Response]:
    """``start_version`` reads the capabilities before anything else."""
    return [_answer(_CAPABILITIES)] if name == "start_version" else []


_VERSION_WRITES = {
    "complete_version": (
        lambda s, **kw: s.complete_version(
            _APP_ID, _VERSION_ID, "up-1", "b" * 64, 1, **kw
        ),
        "POST",
        _QUEUED,
    ),
    "configure_version": (
        lambda s, **kw: s.configure_version(
            _APP_ID, _VERSION_ID, "a", "a/index.html", "static", "c" * 64, 1, **kw
        ),
        "PUT",
        _QUEUED,
    ),
}


@pytest.mark.parametrize("name", sorted(_APP_WRITES))
def test_an_app_write_without_if_match_reads_the_application_first(service, name):
    write, method, answer = _APP_WRITES[name]
    with patch(_REQUEST) as request:
        request.side_effect = [
            *_capabilities_first(name),
            _answer(_APP),
            _answer(answer),
        ]
        write(service)

    read, sent = request.call_args_list[-2:]
    assert read.kwargs["method"] == "GET"
    assert read.kwargs["url"] == f"{_BASE}/{_APP_ID}"
    assert sent.kwargs["method"] == method
    assert sent.kwargs["headers"]["If-Match"] == _APP_ETAG


@pytest.mark.parametrize("name", sorted(_VERSION_WRITES))
def test_a_version_write_without_if_match_reads_the_version_first(service, name):
    write, method, answer = _VERSION_WRITES[name]
    with patch(_REQUEST) as request:
        request.side_effect = [_answer(_VERSION), _answer(answer)]
        write(service)

    read, sent = request.call_args_list
    assert read.kwargs["method"] == "GET"
    assert read.kwargs["url"] == f"{_BASE}/{_APP_ID}/versions/{_VERSION_ID}"
    assert sent.kwargs["method"] == method
    assert sent.kwargs["headers"]["If-Match"] == _VERSION_ETAG


def test_a_given_if_match_is_sent_without_a_read(service):
    with patch(_REQUEST, return_value=_answer(_APP)) as request:
        service.update_application(_APP_ID, '"app:given:9"', name="renamed")

    assert request.call_count == 1
    assert request.call_args.kwargs["headers"]["If-Match"] == '"app:given:9"'


@pytest.mark.parametrize("name", sorted(_APP_WRITES))
def test_an_app_without_etag_raises_not_manager_after_one_request(service, name):
    write = _APP_WRITES[name][0]
    reads = [*_capabilities_first(name), _answer(_READER_APP)]
    with patch(_REQUEST, side_effect=reads) as request:
        with pytest.raises(NotManagerError) as caught:
            write(service)

    # Only reads: any capabilities read first, then the one application read.
    assert request.call_count == len(reads)
    assert request.call_args.kwargs["method"] == "GET"
    assert request.call_args.kwargs["url"] == f"{_BASE}/{_APP_ID}"
    assert UUID(caught.value.idempotency_key).version == 4


def test_a_version_without_etag_raises_not_manager_after_one_request(service):
    version = {key: value for key, value in _VERSION.items() if key != "etag"}
    with patch(_REQUEST, return_value=_answer(version)) as request:
        with pytest.raises(NotManagerError):
            service.complete_version(_APP_ID, _VERSION_ID, "up-1", "b" * 64, 1)

    assert request.call_count == 1


def test_a_failed_read_surfaces_as_its_own_error(service):
    with patch(_REQUEST, return_value=_failure(404, "NOT_FOUND")) as request:
        with pytest.raises(HostedAppNotFoundError) as caught:
            service.activate(_APP_ID, _VERSION_ID)

    assert not isinstance(caught.value, NotManagerError)
    assert request.call_count == 1


@pytest.mark.parametrize(
    "key", ["short", "a" * 15, "a" * 129, "a" * 16 + " b", "a" * 16 + "\n", ""]
)
def test_a_malformed_key_raises_before_anything_is_sent(service, key):
    with patch(_REQUEST) as request:
        with pytest.raises(InvalidRequestError) as caught:
            service.update_application(_APP_ID, name="renamed", idempotency_key=key)
        with pytest.raises(InvalidRequestError):
            service.create_application("demo", "demo app", "p", idempotency_key=key)

    assert request.call_count == 0
    assert caught.value.code == "INVALID_IDEMPOTENCY_KEY"
    assert caught.value.response is None


@pytest.mark.parametrize("key", ["Key.0001:abc-XYZ", "A" * 128])
def test_a_well_formed_key_is_sent_as_given(service, key):
    with patch(_REQUEST, return_value=_answer(_APP)) as request:
        service.activate(_APP_ID, _VERSION_ID, _APP_ETAG, idempotency_key=key)

    assert request.call_args.kwargs["headers"]["Idempotency-Key"] == key


def test_a_failed_write_exposes_the_key_and_the_if_match_it_sent(service):
    with patch(_REQUEST, return_value=_failure(412, "REVISION_CONFLICT")) as request:
        with pytest.raises(RevisionConflictError) as caught:
            service.update_application(
                _APP_ID, _APP_ETAG, name="renamed", idempotency_key=_KEY
            )

    sent = request.call_args.kwargs["headers"]
    assert request.call_count == 1
    assert caught.value.idempotency_key == _KEY == sent["Idempotency-Key"]
    assert caught.value.if_match == _APP_ETAG == sent["If-Match"]


def test_a_failed_write_exposes_the_if_match_it_read(service):
    with patch(_REQUEST) as request:
        request.side_effect = [_answer(_APP), _failure(412, "REVISION_CONFLICT")]
        with pytest.raises(RevisionConflictError) as caught:
            service.update_application(_APP_ID, name="renamed")

    sent = request.call_args.kwargs["headers"]
    assert caught.value.idempotency_key == sent["Idempotency-Key"]
    assert caught.value.if_match == _APP_ETAG == sent["If-Match"]


def test_a_generated_key_is_a_uuid4_and_is_exposed_on_failure(service):
    with patch(_REQUEST, return_value=_failure(409, "IDEMPOTENCY_CONFLICT")) as request:
        with pytest.raises(IdempotencyConflictError) as caught:
            service.activate(_APP_ID, _VERSION_ID, _APP_ETAG)

    sent = request.call_args.kwargs["headers"]["Idempotency-Key"]
    assert UUID(sent).version == 4
    assert caught.value.idempotency_key == sent
    assert caught.value.if_match == _APP_ETAG


def test_deletes_send_exactly_the_json_content_type(service):
    with patch(_REQUEST) as request:
        request.side_effect = [
            _answer(_DELETION, 202),
            _answer({"shared_with": []}),
            _answer({"link": None}),
        ]
        service.delete_application(_APP_ID, _APP_ETAG)
        service.unshare(_APP_ID, ["u-2"])
        service.delete_share_link(_APP_ID)

    for call in request.call_args_list:
        headers = call.kwargs["headers"]
        assert call.kwargs["method"] == "DELETE"
        assert _named(headers, "Content-Type") == ["Content-Type"]
        assert headers["Content-Type"] == "application/json"
        assert _named(headers, "Idempotency-Key") == ["Idempotency-Key"]
    assert request.call_args_list[0].kwargs["json"] is None


def test_the_artifact_put_sends_octet_stream_and_no_key(marked):
    with patch(_REQUEST, return_value=_answer(_RECEIPT)) as request:
        marked.upload_artifact(_APP_ID, _VERSION_ID, b"hello", '"upload:x:1"', 1)

    headers = request.call_args.kwargs["headers"]
    assert headers["Content-Type"] == "application/octet-stream"
    assert headers["If-Match"] == '"upload:x:1"'
    assert headers["X-Upload-Generation"] == "1"
    assert _named(headers, "Idempotency-Key") == []
    assert headers["X-CodeMie-Client"] == _MARKER


_COVER_WRITES = {
    "upload_cover": lambda s, **kw: s.upload_cover(
        _APP_ID, b"png-bytes", "image/png", _APP_ETAG, **kw
    ),
    "remove_cover": lambda s, **kw: s.remove_cover(_APP_ID, _APP_ETAG, **kw),
}


@pytest.mark.parametrize(
    ("status", "code", "error_class"),
    [
        (412, "REVISION_CONFLICT", RevisionConflictError),
        (415, "UNSUPPORTED_MEDIA_TYPE", RequestRejectedError),
    ],
)
def test_a_refused_cover_upload_is_typed_and_exposes_the_key_and_if_match(
    service, status, code, error_class
):
    with patch(_REQUEST, return_value=_failure(status, code)) as request:
        with pytest.raises(error_class) as caught:
            service.upload_cover(
                _APP_ID, b"png-bytes", "image/png", _APP_ETAG, idempotency_key=_KEY
            )

    sent = request.call_args.kwargs["headers"]
    assert request.call_count == 1
    assert sent["Content-Type"] == "image/png"
    assert caught.value.status_code == status
    assert caught.value.code == code
    assert caught.value.idempotency_key == _KEY == sent["Idempotency-Key"]
    assert caught.value.if_match == _APP_ETAG == sent["If-Match"]


def test_a_refused_cover_removal_exposes_the_generated_key_and_if_match(service):
    with patch(_REQUEST, return_value=_failure(412, "REVISION_CONFLICT")) as request:
        with pytest.raises(RevisionConflictError) as caught:
            service.remove_cover(_APP_ID, _APP_ETAG)

    sent = request.call_args.kwargs["headers"]
    assert request.call_count == 1
    assert request.call_args.kwargs["method"] == "DELETE"
    assert UUID(sent["Idempotency-Key"]).version == 4
    assert caught.value.idempotency_key == sent["Idempotency-Key"]
    assert caught.value.if_match == _APP_ETAG == sent["If-Match"]


@pytest.mark.parametrize("name", sorted(_COVER_WRITES))
def test_a_cover_write_with_a_malformed_key_sends_nothing(service, name):
    with patch(_REQUEST) as request:
        with pytest.raises(InvalidRequestError) as caught:
            _COVER_WRITES[name](service, idempotency_key="short")

    assert request.call_count == 0
    assert caught.value.code == "INVALID_IDEMPOTENCY_KEY"
    assert caught.value.response is None


def test_a_busy_conditional_thumbnail_read_is_typed_and_sent_if_none_match(service):
    busy = _failure(503, "STORAGE_UNAVAILABLE", headers={"Retry-After": "7"})
    with patch(_REQUEST, return_value=busy) as request:
        with pytest.raises(ServiceBusyError) as caught:
            service.get_thumbnail(_APP_ID, if_none_match='"cover:1"')

    headers = request.call_args.kwargs["headers"]
    assert headers["If-None-Match"] == '"cover:1"'
    assert caught.value.retry_after == 7
    assert caught.value.idempotency_key is None
    assert caught.value.if_match is None


def test_request_passes_stream_and_timeout_through(service):
    with patch(_REQUEST, return_value=_answer(None, 204)) as request:
        service._api.request(
            "GET", "/v1/anything", requests.Response, stream=True, timeout=7
        )
        streamed = request.call_args.kwargs
        service._api.request("GET", "/v1/anything", requests.Response)

    assert (streamed["stream"], streamed["timeout"]) == (True, 7)
    assert request.call_args.kwargs["stream"] is False
    assert request.call_args.kwargs["timeout"] is None


# --- Client marker ----------------------------------------------------------------------------


def test_the_marker_is_sent_exactly_once_on_every_write(marked):
    with patch(_REQUEST) as request:
        request.side_effect = [
            _answer(_APP, 201),
            _answer(_APP),
            _answer(_DELETION, 202),
            _answer({"shared_with": []}),
            _answer({"link": None}),
            _answer({"app_id": _APP_ID}),
            _answer(_LAUNCH),
            _answer(_APP),
            _answer(_APP),
            _answer(_APP),
        ]
        marked.create_application("demo", "demo app", "demo-project")
        marked.update_application(_APP_ID, _APP_ETAG, name="renamed")
        marked.delete_application(_APP_ID, _APP_ETAG)
        marked.share_with_users(_APP_ID, ["u-2"])
        marked.create_share_link(_APP_ID)
        marked.open_share_link("share-token")
        marked.launch(_APP_ID)
        marked.suspend_application(_APP_ID, "policy")
        marked.upload_cover(_APP_ID, b"png-bytes", "image/png", _APP_ETAG)
        marked.remove_cover(_APP_ID, _APP_ETAG)

    # The cover upload sends its raw image under its own type; every other write is JSON.
    content_types = ["application/json"] * 8 + ["image/png", "application/json"]
    assert request.call_count == len(content_types)
    for call, content_type in zip(request.call_args_list, content_types, strict=True):
        headers = call.kwargs["headers"]
        assert _named(headers, "X-CodeMie-Client") == ["X-CodeMie-Client"]
        assert headers["X-CodeMie-Client"] == _MARKER
        assert _named(headers, "Content-Type") == ["Content-Type"]
        assert headers["Content-Type"] == content_type
        assert headers["Idempotency-Key"]


def test_reads_carry_no_marker_and_no_key(marked):
    capabilities = {"create": True, "view": True, "limits": {}}
    with patch(_REQUEST) as request:
        request.side_effect = [
            _answer(capabilities),
            _answer(_APP),
            _answer(None, 204),
            _answer(None, 304),
            _answer({"items": [], "next_cursor": None}),
            _answer(_VERSION),
        ]
        marked.capabilities()
        marked.get_application(_APP_ID)
        thumbnail = marked.get_thumbnail(_APP_ID)
        unchanged = marked.get_thumbnail(_APP_ID, if_none_match='"cover:1"')
        marked.list_applications()
        marked.get_version(_APP_ID, _VERSION_ID)

    assert isinstance(thumbnail, requests.Response)
    assert thumbnail.status_code == 204
    assert unchanged.status_code == 304
    plain, conditional = request.call_args_list[2:4]
    assert _named(plain.kwargs["headers"], "If-None-Match") == []
    assert conditional.kwargs["headers"]["If-None-Match"] == '"cover:1"'
    for call in request.call_args_list:
        headers = call.kwargs["headers"]
        assert call.kwargs["method"] == "GET"
        assert _named(headers, "X-CodeMie-Client") == []
        assert _named(headers, "Idempotency-Key") == []


def test_without_a_marker_no_marker_header_is_sent(service):
    with patch(_REQUEST, return_value=_answer(_APP)) as request:
        service.activate(_APP_ID, _VERSION_ID, _APP_ETAG)

    assert _named(request.call_args.kwargs["headers"], "X-CodeMie-Client") == []


def test_with_token_keeps_the_marker(marked):
    other = marked.with_token("other-token")
    with patch(_REQUEST, return_value=_answer(_APP)) as request:
        other.activate(_APP_ID, _VERSION_ID, _APP_ETAG)

    headers = request.call_args.kwargs["headers"]
    assert headers["X-CodeMie-Client"] == _MARKER
    assert headers["Authorization"] == "Bearer other-token"


@pytest.mark.parametrize("marker", ["a\r\nb", "a\nb", "a\rb", ""])
def test_a_marker_that_is_not_one_line_is_refused(marker):
    with pytest.raises(ValueError):
        HostedApplicationService(_HOST, "token", client_marker=marker)


def _client(**kwargs) -> CodeMieClient:
    with patch("codemie_sdk.client.client.KeycloakCredentials") as credentials:
        credentials.return_value.get_token.return_value = "t"
        return CodeMieClient(
            auth_server_url="https://auth.example.com",
            auth_realm_name="realm",
            codemie_api_domain=_HOST,
            auth_client_id="id",
            auth_client_secret="secret",
            **kwargs,
        )


def test_the_client_gives_the_marker_to_the_hosted_service_only():
    client = _client(client_marker=_MARKER)
    with patch(_REQUEST) as request:
        request.side_effect = [_answer(_APP), _answer(None, 204)]
        client.hosted_applications.activate(_APP_ID, _VERSION_ID, _APP_ETAG)
        client.budgets.delete("budget-1")

    hosted, other = request.call_args_list
    assert hosted.kwargs["headers"]["X-CodeMie-Client"] == _MARKER
    assert _named(other.kwargs["headers"], "X-CodeMie-Client") == []


def test_the_client_refuses_a_marker_with_a_line_break():
    with pytest.raises(ValueError):
        _client(client_marker="a\r\nb")


_VERSION_CHANGES = {
    "complete_version": lambda s, **kw: s.complete_version(
        _APP_ID, _VERSION_ID, "up-1", "b" * 64, 1, **kw
    ),
    "configure_version": lambda s, **kw: s.configure_version(
        _APP_ID, _VERSION_ID, "dist", "index.html", "static", "digest", 1, **kw
    ),
    "cancel_version": lambda s, **kw: s.cancel_version(_APP_ID, _VERSION_ID, **kw),
    "retry_version": lambda s, **kw: s.retry_version(_APP_ID, _VERSION_ID, **kw),
    "reset_upload": lambda s, **kw: s.reset_upload(_APP_ID, _VERSION_ID, **kw),
}
_REVISION_WRITES = {
    **{name: entry[0] for name, entry in _APP_WRITES.items()},
    **_VERSION_CHANGES,
}


@pytest.mark.parametrize("name", sorted(_REVISION_WRITES))
def test_a_key_without_if_match_is_refused_and_nothing_is_sent(service, name):
    with patch(_REQUEST) as request:
        with pytest.raises(InvalidRequestError) as caught:
            _REVISION_WRITES[name](service, idempotency_key=_KEY)

    request.assert_not_called()
    assert caught.value.code == "INVALID_REQUEST"
    assert "idempotency_key needs if_match" in str(caught.value)


def test_create_takes_a_key_alone_as_it_reads_no_revision(service):
    with patch(_REQUEST, return_value=_answer(_APP, 201)) as request:
        service.create_application(
            "demo", "demo app", "demo-project", idempotency_key=_KEY
        )

    assert request.call_args.kwargs["headers"]["Idempotency-Key"] == _KEY


class _Platform:
    """The platform's replay rule: a key replays its answer only with the same If-Match.

    The first answer is lost on the way back (a dropped connection), though the change was kept.
    """

    def __init__(self):
        self.seen: dict[str, str | None] = {}

    def __call__(self, **kwargs):
        headers = kwargs["headers"]
        key, if_match = headers["Idempotency-Key"], headers.get("If-Match")
        if key in self.seen and self.seen[key] != if_match:
            return _failure(409, "IDEMPOTENCY_CONFLICT")
        first = key not in self.seen
        self.seen[key] = if_match
        if first:
            raise requests.ConnectionError("connection reset")
        return _answer(_APP)


def test_a_lost_answer_is_replayed_with_the_key_and_if_match_of_the_error(service):
    with patch(_REQUEST, side_effect=_Platform()):
        with pytest.raises(requests.ConnectionError) as lost:
            service.update_application(
                _APP_ID, _APP_ETAG, name="renamed", idempotency_key=_KEY
            )
        replayed = service.update_application(
            _APP_ID,
            lost.value.if_match,
            name="renamed",
            idempotency_key=lost.value.idempotency_key,
        )

    assert (lost.value.idempotency_key, lost.value.if_match) == (_KEY, _APP_ETAG)
    assert replayed.id == _APP_ID


def test_a_repeat_with_a_newer_revision_is_a_conflict_as_a_key_only_retry_would_be(
    service,
):
    with patch(_REQUEST, side_effect=_Platform()):
        with pytest.raises(requests.ConnectionError):
            service.update_application(
                _APP_ID, _APP_ETAG, name="renamed", idempotency_key=_KEY
            )
        with pytest.raises(IdempotencyConflictError):
            service.update_application(
                _APP_ID, f'"app:{_APP_ID}:4"', name="renamed", idempotency_key=_KEY
            )


def test_a_change_without_an_answer_keeps_its_key_and_if_match_on_the_requests_error(
    service,
):
    with patch(_REQUEST, side_effect=requests.Timeout("read timed out")) as request:
        with pytest.raises(requests.Timeout) as caught:
            service.delete_application(_APP_ID, _APP_ETAG)

    sent = request.call_args.kwargs["headers"]
    assert caught.value.idempotency_key == sent["Idempotency-Key"]
    assert caught.value.if_match == _APP_ETAG == sent["If-Match"]


def test_a_create_without_an_answer_keeps_the_callers_key(service):
    with patch(_REQUEST, side_effect=requests.ConnectionError("reset")):
        with pytest.raises(requests.ConnectionError) as caught:
            service.create_application(
                "demo", "demo app", "demo-project", idempotency_key=_KEY
            )

    assert caught.value.idempotency_key == _KEY
    assert caught.value.if_match is None


def test_a_read_without_an_answer_is_raised_as_it_came(service):
    error = requests.ConnectionError("reset")
    with patch(_REQUEST, side_effect=error):
        with pytest.raises(requests.ConnectionError) as caught:
            service.get_application(_APP_ID)

    assert caught.value is error
    assert not hasattr(caught.value, "idempotency_key")
