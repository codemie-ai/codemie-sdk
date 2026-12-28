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

"""Unit tests for the upload pre-check, ``upload_version`` and ``wait_for_validation``."""

import hashlib
import json
from unittest.mock import patch

import pytest
import requests
from pydantic import ValidationError

import codemie_sdk
from codemie_sdk.exceptions import (
    AccountNotSupportedError,
    AuthenticationRequiredError,
    FeatureDisabledError,
    HostedAppError,
    HostedAppNotFoundError,
    InvalidRequestError,
    ServiceBusyError,
    ServiceUnavailableError,
    UnsupportedArtifactError,
    UploadTooLargeError,
    ValidationTimeoutError,
)
from codemie_sdk.models.hosted_application import (
    HostedApplicationUploadHandle,
    HostedApplicationValidationOutcome,
    HostedApplicationVersionQueued,
)
from codemie_sdk.services.hosted_application import (
    RETRYABLE_VALIDATION_CODES,
    HostedApplicationService,
)

_REQUEST = "codemie_sdk.utils.http.requests.request"
_HOST = "https://your-codemie-host.example.com"
_BASE = f"{_HOST}/v1/hosted-applications"
_APP_ID = "app-1"
_MIB = 1024 * 1024

# Capabilities bodies as the backend answers them: an unavailable account, and one that may create.
_UNAVAILABLE = {
    "create": False,
    "view": False,
    "disabled_reason": "Application hosting is unavailable",
    "launch_policy": None,
    "limits": {},
}
_AVAILABLE = {
    "create": True,
    "view": True,
    "disabled_reason": None,
    "launch_policy": {"mode": "sandboxed"},
    "limits": {
        "html_bytes": 20 * _MIB,
        "zip_bytes": 100 * _MIB,
        "expanded_bytes": 500 * _MIB,
        "file_bytes": 50 * _MIB,
        "files": 5000,
    },
}
_APP = {"id": _APP_ID, "name": "demo", "etag": "app-etag-3"}
_STARTED = {
    "version_id": "ver-1",
    "sequence": 1,
    "upload_id": "up-1",
    "generation": 2,
    "upload_etag": "upload-etag-1",
    "version_etag": "version-etag-1",
    "app_etag": "app-etag-3",
    "limits": {},
}
_RECEIPT = {
    "upload_id": "up-1",
    "generation": 2,
    "state": "stored",
    "received_bytes": 5,
    "sha256": "x",
    "upload_etag": "upload-etag-2",
    "version_etag": "version-etag-2",
}
_QUEUED = {"job_id": "job-1", "state": "queued", "version_etag": "version-etag-3"}
_REPORT = {
    "state": "awaiting_configuration",
    "roots": ["dist"],
    "entries": ["dist/index.html"],
    "warnings": [],
    "errors": [],
    "file_count": 2,
    "expanded_bytes": 10,
    "candidate_manifest_digest": "digest-1",
    "configuration_revision": 4,
}


def _answer(body, status: int = 200, headers: dict | None = None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = b"" if body is None else json.dumps(body).encode()
    response.headers.update(headers or {})
    response.url = _BASE
    return response


def _failure(code: str, status: int, headers: dict | None = None) -> requests.Response:
    body = {"error": {"message": f"backend says {code}", "details": {"code": code}}}
    return _answer(body, status, headers)


def _version(state: str, **details) -> dict:
    return {
        "id": "ver-1",
        "sequence": 1,
        "validation_state": state,
        "job": {"details": details} if details else None,
    }


@pytest.fixture
def service() -> HostedApplicationService:
    return HostedApplicationService(_HOST, "token")


@pytest.fixture
def clock(monkeypatch):
    """A fake clock: ``sleep`` advances ``monotonic`` and records the pause."""
    state = {"now": 0.0, "sleeps": []}

    def sleep(seconds: float) -> None:
        state["sleeps"].append(seconds)
        state["now"] += seconds

    monkeypatch.setattr("codemie_sdk.services.hosted_application.time.sleep", sleep)
    monkeypatch.setattr(
        "codemie_sdk.services.hosted_application.time.monotonic",
        lambda: state["now"],
    )
    return state


def _sent(mock) -> list[tuple[str, str]]:
    return [
        (call.kwargs["method"], call.kwargs["url"].removeprefix(_BASE))
        for call in mock.call_args_list
    ]


def _zip_start(service, byte_size: int, **kw):
    return service.start_version(_APP_ID, "site.zip", "zip", byte_size, **kw)


# --- Pre-check in start_version ---------------------------------------------------------------


def test_an_oversize_zip_is_refused_after_the_capabilities_read_alone(service):
    with patch(_REQUEST, side_effect=[_answer(_AVAILABLE)]) as request:
        with pytest.raises(UploadTooLargeError):
            _zip_start(service, 150 * _MIB)

    assert _sent(request) == [("GET", "/capabilities")]


def test_a_zip_at_the_limit_reaches_the_start_request(service):
    with patch(
        _REQUEST,
        side_effect=[_answer(_AVAILABLE), _answer(_APP), _answer(_STARTED, 201)],
    ) as request:
        _zip_start(service, 100 * _MIB)

    assert _sent(request) == [
        ("GET", "/capabilities"),
        ("GET", f"/{_APP_ID}"),
        ("POST", f"/{_APP_ID}/versions"),
    ]


def test_a_txt_file_is_an_unsupported_artifact(service):
    with patch(_REQUEST, side_effect=[_answer(_AVAILABLE)]) as request:
        with pytest.raises(UnsupportedArtifactError):
            service.start_version(_APP_ID, "notes.txt", "html", 3)

    assert _sent(request) == [("GET", "/capabilities")]


def test_a_kind_that_differs_from_the_extension_is_refused_case_insensitively(service):
    with patch(_REQUEST, side_effect=[_answer(_AVAILABLE)]):
        with pytest.raises(UnsupportedArtifactError):
            service.start_version(_APP_ID, "SITE.ZIP", "html", 3)

    with patch(
        _REQUEST,
        side_effect=[_answer(_AVAILABLE), _answer(_APP), _answer(_STARTED, 201)],
    ) as request:
        service.start_version(_APP_ID, "Page.HTM", "html", 3)

    assert _sent(request)[-1] == ("POST", f"/{_APP_ID}/versions")


def test_empty_limits_skip_the_size_check(service):
    empty = {**_AVAILABLE, "limits": {}}
    with patch(
        _REQUEST, side_effect=[_answer(empty), _answer(_APP), _answer(_STARTED, 201)]
    ) as request:
        _zip_start(service, 900 * _MIB)

    assert _sent(request)[-1] == ("POST", f"/{_APP_ID}/versions")


def test_limits_without_the_key_of_the_type_are_unavailable(service):
    partial = {**_AVAILABLE, "limits": {"html_bytes": _MIB}}
    with patch(_REQUEST, side_effect=[_answer(partial)]) as request:
        with pytest.raises(HostedAppError) as caught:
            _zip_start(service, 5)

    assert caught.value.code == "LIMITS_UNAVAILABLE"
    assert _sent(request) == [("GET", "/capabilities")]


@pytest.mark.parametrize(
    ("code", "status", "error"),
    [
        ("FEATURE_DISABLED", 403, FeatureDisabledError),
        ("ACCOUNT_NOT_SUPPORTED", 403, AccountNotSupportedError),
        ("AUTHENTICATION_REQUIRED", 401, AuthenticationRequiredError),
    ],
)
def test_without_create_the_local_check_is_skipped_and_the_start_refusal_maps(
    service, code, status, error
):
    with patch(
        _REQUEST,
        side_effect=[_answer(_UNAVAILABLE), _answer(_APP), _failure(code, status)],
    ) as request:
        with pytest.raises(error):
            _zip_start(service, 900 * _MIB)

    assert _sent(request)[-1] == ("POST", f"/{_APP_ID}/versions")


def test_a_malformed_key_sends_nothing_not_even_the_capabilities_read(service):
    with patch(_REQUEST) as request:
        with pytest.raises(InvalidRequestError):
            _zip_start(service, 5, idempotency_key="short")

    request.assert_not_called()


# --- upload_version ---------------------------------------------------------------------------


class _Backend:
    """Routes the mocked transport by method and path, and records what was sent."""

    def __init__(self, put=None, complete=None, start=None, version=None):
        self.put = put if put is not None else _answer(_RECEIPT)
        self.complete = complete if complete is not None else _answer(_QUEUED, 202)
        self.start = start if start is not None else _answer(_STARTED, 201)
        # The version read after a failed step; by default it gets no answer either.
        self.version = (
            version if version is not None else requests.ConnectionError("no answer")
        )
        self.calls: list[dict] = []
        self.put_body: bytes | None = None

    def __call__(self, **kwargs):
        method, path = kwargs["method"], kwargs["url"].removeprefix(_BASE)
        self.calls.append(kwargs)
        if path == "/capabilities":
            return _answer(_AVAILABLE)
        if method == "GET" and path == f"/{_APP_ID}":
            return _answer(_APP)
        if method == "GET" and path == f"/{_APP_ID}/versions/ver-1":
            return self._reply(self.version)
        if path == f"/{_APP_ID}/versions":
            return self._reply(self.start)
        if method == "PUT":
            data = kwargs["data"]
            self.put_body = data if isinstance(data, bytes) else data.read()
            return self._reply(self.put)
        if path.endswith("/complete"):
            return self._reply(self.complete)
        raise AssertionError(f"unexpected {method} {path}")

    @staticmethod
    def _reply(value):
        if isinstance(value, BaseException):
            raise value
        return value

    def sent(self, method: str) -> list[dict]:
        return [c for c in self.calls if c["method"] == method]


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def test_upload_version_starts_transfers_and_completes_bytes(service):
    content = b"<html></html>"
    backend = _Backend()
    with patch(_REQUEST, side_effect=backend):
        result = service.upload_version(_APP_ID, content, filename="index.html")

    assert isinstance(result, HostedApplicationVersionQueued)
    assert result.state == "queued"
    assert result.version_id == "ver-1"
    assert result.version_etag == "version-etag-3"
    assert type(result) is codemie_sdk.HostedApplicationUploadResult
    start, complete = backend.sent("POST")
    assert start["json"] == {
        "filename": "index.html",
        "artifact_kind": "html",
        "byte_size": len(content),
        "routing_mode": "static",
        "sha256": _sha(content),
    }
    assert start["headers"]["If-Match"] == "app-etag-3"
    (put,) = backend.sent("PUT")
    assert backend.put_body == content
    assert put["url"] == f"{_BASE}/{_APP_ID}/versions/ver-1/artifact"
    assert put["headers"]["If-Match"] == "upload-etag-1"
    assert put["headers"]["X-Upload-Generation"] == "2"
    assert put["headers"]["Content-Type"] == "application/octet-stream"
    assert "Idempotency-Key" not in put["headers"]
    assert complete["json"] == {
        "generation": 2,
        "upload_id": "up-1",
        "sha256": _sha(content),
    }
    assert complete["headers"]["If-Match"] == "version-etag-2"
    assert complete["headers"]["Idempotency-Key"] != start["headers"]["Idempotency-Key"]
    # Complete never self-reads: only the capabilities and the application were read.
    assert [c["url"] for c in backend.sent("GET")] == [
        f"{_BASE}/capabilities",
        f"{_BASE}/{_APP_ID}",
    ]


def test_upload_version_streams_a_file_twice_and_takes_the_name_from_the_path(
    service, tmp_path
):
    content = b"zip bytes"
    path = tmp_path / "site.zip"
    path.write_bytes(content)
    backend = _Backend()
    with patch(_REQUEST, side_effect=backend):
        service.upload_version(
            _APP_ID,
            path,
            routing_mode="spa_history",
            site_root_hint="dist",
            if_match="caller-etag",
        )

    start = backend.sent("POST")[0]
    assert start["json"] == {
        "filename": "site.zip",
        "artifact_kind": "zip",
        "byte_size": len(content),
        "routing_mode": "spa_history",
        "sha256": _sha(content),
        "site_root_hint": "dist",
    }
    assert start["headers"]["If-Match"] == "caller-etag"
    body = backend.sent("PUT")[0]["data"]
    assert not isinstance(body, bytes)
    assert body.closed
    assert backend.put_body == content
    assert [c["url"] for c in backend.sent("GET")] == [f"{_BASE}/capabilities"]


def test_upload_version_takes_a_string_path_too(service, tmp_path):
    path = tmp_path / "index.html"
    path.write_bytes(b"<p>")
    backend = _Backend()
    with patch(_REQUEST, side_effect=backend):
        service.upload_version(_APP_ID, str(path))

    assert backend.sent("POST")[0]["json"]["filename"] == "index.html"


def test_upload_version_sends_the_callers_key_on_the_start_so_a_retry_replays_it(
    service,
):
    key = "upload-key-0000000000001"
    backend = _Backend()
    with patch(_REQUEST, side_effect=backend):
        service.upload_version(
            _APP_ID, b"x", filename="a.html", if_match="app-etag-3", idempotency_key=key
        )

    start, complete = backend.sent("POST")
    assert start["headers"]["Idempotency-Key"] == key
    assert start["headers"]["If-Match"] == "app-etag-3"
    assert complete["headers"]["Idempotency-Key"] != key
    # With the caller's If-Match the application is not read: only the capabilities are.
    assert len(backend.sent("GET")) == 1


def test_upload_version_refuses_a_key_without_if_match_before_reading_the_file(
    service, tmp_path
):
    with patch(_REQUEST) as request:
        with pytest.raises(InvalidRequestError) as caught:
            service.upload_version(
                _APP_ID,
                tmp_path / "missing.html",
                idempotency_key="upload-key-0000000000001",
            )

    request.assert_not_called()
    assert "idempotency_key needs if_match" in str(caught.value)


def test_an_upload_handle_names_only_the_steps_after_start():
    with pytest.raises(ValidationError):
        HostedApplicationUploadHandle(
            step="start", version_id="ver-1", upload_id="up-1", generation=1
        )


def test_bytes_without_a_filename_send_nothing(service):
    with patch(_REQUEST) as request:
        with pytest.raises(InvalidRequestError):
            service.upload_version(_APP_ID, b"x")

    request.assert_not_called()


def test_a_put_failure_carries_the_transfer_handle_and_never_cancels(service):
    backend = _Backend(put=_failure("STORAGE_UNAVAILABLE", 503, {"Retry-After": "5"}))
    with patch(_REQUEST, side_effect=backend):
        with pytest.raises(ServiceBusyError) as caught:
            service.upload_version(_APP_ID, b"x", filename="a.html")

    handle = caught.value.upload_handle
    assert isinstance(handle, HostedApplicationUploadHandle)
    # The version re-read got no answer, so the handle keeps the start's etags.
    assert handle.model_dump() == {
        "step": "transfer",
        "version_id": "ver-1",
        "upload_id": "up-1",
        "generation": 2,
        "version_etag": "version-etag-1",
        "upload_etag": "upload-etag-1",
        "sha256": _sha(b"x"),
    }
    assert len(backend.sent("POST")) == 1


def test_a_put_failure_re_reads_the_version_into_the_handle(service):
    # The platform moved the etags when it accepted the transfer, before the bytes failed.
    moved = {
        **_version("uploading"),
        "etag": "version-etag-5",
        "upload": {"etag": "upload-etag-5", "generation": 2},
    }
    backend = _Backend(put=requests.ConnectionError("reset"), version=_answer(moved))
    with patch(_REQUEST, side_effect=backend):
        with pytest.raises(HostedAppError) as caught:
            service.upload_version(_APP_ID, b"x", filename="a.html")

    handle = caught.value.upload_handle
    assert (handle.version_etag, handle.upload_etag, handle.generation) == (
        "version-etag-5",
        "upload-etag-5",
        2,
    )
    assert handle.sha256 == _sha(b"x")
    # The wrapper keeps the If-Match the transfer sent; it carries no key.
    assert caught.value.if_match == "upload-etag-1"
    assert caught.value.idempotency_key is None
    assert isinstance(caught.value.__cause__, requests.ConnectionError)


def test_a_complete_without_an_answer_keeps_its_key_on_the_wrapper(service):
    backend = _Backend(complete=requests.ConnectionError("reset"))
    with patch(_REQUEST, side_effect=backend):
        with pytest.raises(HostedAppError) as caught:
            service.upload_version(_APP_ID, b"x", filename="a.html")

    complete = backend.sent("POST")[1]
    assert caught.value.upload_handle.step == "complete"
    assert caught.value.idempotency_key == complete["headers"]["Idempotency-Key"]
    assert caught.value.if_match == "version-etag-2"


def test_a_complete_failure_carries_the_complete_handle_with_receipt_etags(service):
    backend = _Backend(complete=_failure("REVISION_CONFLICT", 409))
    with patch(_REQUEST, side_effect=backend):
        with pytest.raises(HostedAppError) as caught:
            service.upload_version(_APP_ID, b"x", filename="a.html")

    handle = caught.value.upload_handle
    assert handle.step == "complete"
    assert handle.version_etag == "version-etag-2"
    assert handle.upload_etag == "upload-etag-2"
    assert len(backend.sent("POST")) == 2


def test_a_failure_that_is_not_hosted_is_wrapped_with_its_cause(service):
    cause = OSError("disk gone")
    backend = _Backend()

    def fail_on_put(**kwargs):
        if kwargs["method"] == "PUT":
            raise cause
        return backend(**kwargs)

    with patch(_REQUEST, side_effect=fail_on_put):
        with pytest.raises(HostedAppError) as caught:
            service.upload_version(_APP_ID, b"x", filename="a.html")

    assert caught.value.__cause__ is cause
    assert caught.value.upload_handle.step == "transfer"


def test_an_error_at_start_has_no_upload_handle(service):
    backend = _Backend(start=_failure("QUOTA_EXCEEDED", 409))
    with patch(_REQUEST, side_effect=backend):
        with pytest.raises(HostedAppError) as caught:
            service.upload_version(_APP_ID, b"x", filename="a.html")

    assert caught.value.code == "QUOTA_EXCEEDED"
    assert caught.value.upload_handle is None


# --- wait_for_validation ----------------------------------------------------------------------


def test_the_retryable_codes_are_the_backend_set():
    assert isinstance(RETRYABLE_VALIDATION_CODES, frozenset)
    assert RETRYABLE_VALIDATION_CODES == {
        "CONTENT_UNAVAILABLE",
        "SERVICE_BUSY",
        "STORAGE_IMMUTABLE",
        "STORAGE_LIMIT",
        "STORAGE_UNAVAILABLE",
        "UPLOAD_SIZE_MISMATCH",
        "VALIDATION_UNAVAILABLE",
        "WRITER_ACTIVE",
    }
    assert codemie_sdk.RETRYABLE_VALIDATION_CODES is RETRYABLE_VALIDATION_CODES


def test_wait_polls_through_a_retryable_failure_and_returns_the_report(service, clock):
    answers = [
        _answer(_version("queued")),
        _answer(_version("failed", error_code="VALIDATION_UNAVAILABLE", retry_count=1)),
        _answer(_version("awaiting_configuration")),
        _answer(_REPORT),
    ]
    with patch(_REQUEST, side_effect=answers) as request:
        outcome = service.wait_for_validation(_APP_ID, "ver-1", interval=5)

    assert isinstance(outcome, HostedApplicationValidationOutcome)
    assert outcome.version.validation_state == "awaiting_configuration"
    assert outcome.report.roots == ["dist"]
    assert outcome.report.entries == ["dist/index.html"]
    assert outcome.report.candidate_manifest_digest == "digest-1"
    assert outcome.report.configuration_revision == 4
    assert _sent(request) == [
        ("GET", f"/{_APP_ID}/versions/ver-1"),
        ("GET", f"/{_APP_ID}/versions/ver-1"),
        ("GET", f"/{_APP_ID}/versions/ver-1"),
        ("GET", f"/{_APP_ID}/versions/ver-1/validation"),
    ]
    assert clock["sleeps"] == [5, 5]


def test_each_poll_gets_a_request_timeout_of_at_most_30_seconds(service, clock):
    with patch(_REQUEST, return_value=_answer(_version("accepted"))) as request:
        service.wait_for_validation(_APP_ID, "ver-1", timeout=10)
        service.wait_for_validation(_APP_ID, "ver-1", timeout=600)

    assert request.call_args_list[0].kwargs["timeout"] == 10
    assert request.call_args_list[1].kwargs["timeout"] == 30


def test_a_failed_version_at_retry_count_3_returns_with_its_report(service, clock):
    answers = [
        _answer(_version("failed", error_code="VALIDATION_UNAVAILABLE", retry_count=3)),
        _answer({**_REPORT, "state": "failed"}),
    ]
    with patch(_REQUEST, side_effect=answers):
        outcome = service.wait_for_validation(_APP_ID, "ver-1")

    assert outcome.version.validation_state == "failed"
    assert outcome.report.state == "failed"


def test_a_retryable_failure_without_retry_count_counts_as_zero(service, clock):
    answers = [
        _answer(_version("failed", error_code="STORAGE_LIMIT")),
        _answer(_version("accepted")),
    ]
    with patch(_REQUEST, side_effect=answers):
        outcome = service.wait_for_validation(_APP_ID, "ver-1")

    assert outcome.version.validation_state == "accepted"


def test_a_failed_version_with_another_code_returns_at_once(service, clock):
    answers = [
        _answer(_version("failed", error_code="ARCHIVE_INVALID")),
        _answer(_REPORT),
    ]
    with patch(_REQUEST, side_effect=answers) as request:
        outcome = service.wait_for_validation(_APP_ID, "ver-1")

    assert outcome.version.validation_state == "failed"
    assert len(request.call_args_list) == 2


def test_an_accepted_version_returns_without_a_report(service, clock):
    with patch(_REQUEST, side_effect=[_answer(_version("accepted"))]) as request:
        outcome = service.wait_for_validation(_APP_ID, "ver-1")

    assert outcome.report is None
    assert len(request.call_args_list) == 1


def test_a_503_on_one_poll_waits_at_least_its_retry_after_and_goes_on(service, clock):
    answers = [
        _failure("STORAGE_UNAVAILABLE", 503, {"Retry-After": "12"}),
        _answer(_version("accepted")),
    ]
    with patch(_REQUEST, side_effect=answers) as request:
        outcome = service.wait_for_validation(_APP_ID, "ver-1", interval=5)

    assert outcome.version.validation_state == "accepted"
    assert clock["sleeps"] == [12]
    assert len(request.call_args_list) == 2


@pytest.mark.parametrize(
    "unavailable",
    [_answer(None, 503), _failure("STORAGE_UNAVAILABLE", 503)],
    ids=["no-code", "storage-unavailable"],
)
def test_a_503_without_retry_after_stops_the_poll_at_once(service, clock, unavailable):
    with patch(_REQUEST, side_effect=[unavailable]) as request:
        with pytest.raises(ServiceUnavailableError):
            service.wait_for_validation(_APP_ID, "ver-1", interval=5)

    assert len(request.call_args_list) == 1
    assert clock["sleeps"] == []


@pytest.mark.parametrize(
    "failure",
    [
        requests.ConnectionError("reset"),
        requests.ReadTimeout("read timed out"),
        "502",
        "504",
    ],
)
def test_a_poll_that_fails_in_passing_is_repeated(service, clock, failure):
    if isinstance(failure, str):
        failure = _failure("GATEWAY", int(failure))
    answers = [failure, _answer(_version("accepted"))]
    with patch(_REQUEST, side_effect=answers) as request:
        outcome = service.wait_for_validation(_APP_ID, "ver-1", interval=5)

    assert outcome.version.validation_state == "accepted"
    assert len(request.call_args_list) == 2
    assert clock["sleeps"] == [5]


def test_the_report_is_read_inside_the_wait_and_repeated_when_it_fails(service, clock):
    answers = [
        _answer(_version("awaiting_configuration")),
        requests.ConnectionError("reset"),
        _answer(_version("awaiting_configuration")),
        _answer(_REPORT),
    ]
    with patch(_REQUEST, side_effect=answers) as request:
        outcome = service.wait_for_validation(_APP_ID, "ver-1", timeout=600, interval=5)

    assert outcome.report.configuration_revision == 4
    report_call = request.call_args_list[3]
    assert report_call.kwargs["url"].endswith("/versions/ver-1/validation")
    assert report_call.kwargs["timeout"] == 30


def test_a_500_the_server_answered_is_not_repeated(service, clock):
    with patch(_REQUEST, side_effect=[_failure("INTERNAL_ERROR", 500)]) as request:
        with pytest.raises(HostedAppError) as caught:
            service.wait_for_validation(_APP_ID, "ver-1")

    assert caught.value.status_code == 500
    assert len(request.call_args_list) == 1


def test_the_timeout_keeps_the_last_passing_failure_as_its_cause(service, clock):
    last = requests.ConnectionError("still down")
    with patch(_REQUEST, side_effect=[requests.ReadTimeout("slow"), last, last]):
        with pytest.raises(ValidationTimeoutError) as caught:
            service.wait_for_validation(_APP_ID, "ver-1", timeout=12, interval=5)

    assert caught.value.__cause__ is last


def test_a_404_on_a_poll_propagates(service, clock):
    with patch(_REQUEST, side_effect=[_failure("NOT_FOUND", 404)]):
        with pytest.raises(HostedAppNotFoundError):
            service.wait_for_validation(_APP_ID, "ver-1")


def test_wait_raises_a_timeout_and_never_sleeps_past_the_deadline(service, clock):
    with patch(_REQUEST, return_value=_answer(_version("validating"))) as request:
        with pytest.raises(ValidationTimeoutError):
            service.wait_for_validation(_APP_ID, "ver-1", timeout=12, interval=5)

    assert len(request.call_args_list) == 3
    assert clock["sleeps"] == [5, 5, 2]
