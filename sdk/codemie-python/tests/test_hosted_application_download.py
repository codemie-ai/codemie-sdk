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

"""Unit tests for ``download_original`` and its 404 classifier."""

import io
import json
from unittest.mock import patch

import pytest
import requests

import codemie_sdk
from codemie_sdk.exceptions import (
    AccountNotSupportedError,
    HostedAppError,
    HostedAppNotFoundError,
    NoLiveVersionError,
    NotManagerError,
    ServiceBusyError,
    VersionNotDownloadableError,
)
from codemie_sdk.models.hosted_application import HostedApplicationDownload
from codemie_sdk.services.hosted_application import HostedApplicationService

_REQUEST = "codemie_sdk.utils.http.requests.request"
_HOST = "https://your-codemie-host.example.com"
_BASE = f"{_HOST}/v1/hosted-applications"
_APP_ID = "app-1"
_APP = {
    "id": _APP_ID,
    "name": "demo",
    "etag": "app-etag-3",
    "user_abilities": ["read", "write"],
    "has_active_version": True,
}
_APP_ACTIVE = {**_APP, "active_version_id": "ver-9"}


class _Body(io.BytesIO):
    """A body that remembers how far it was read before it was closed."""

    read_to = 0

    def close(self):
        self.read_to = self.tell()
        super().close()


class _Streamed(requests.Response):
    """A streamed answer whose body can only be read through ``iter_content``."""

    @property
    def content(self):  # type: ignore[override]
        if self._content is False:
            raise AssertionError("the body of a download must not be read whole")
        return self._content

    close_calls = 0

    def close(self):
        self.close_calls += 1
        super().close()


def _stream(
    body: bytes = b"", status: int = 200, headers: dict | None = None
) -> requests.Response:
    response = _Streamed()
    response.status_code = status
    response.raw = _Body(body)
    response.headers.update(headers or {})
    response.url = _BASE
    return response


def _answer(body, status: int = 200) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(body).encode()
    response.url = _BASE
    return response


def _refusal(code: str, status: int, headers: dict | None = None):
    body = {"error": {"message": f"backend says {code}", "details": {"code": code}}}
    return _stream(json.dumps(body).encode(), status, headers)


def _sent(mock) -> list[tuple[str, str]]:
    return [
        (call.kwargs["method"], call.kwargs["url"].removeprefix(_BASE))
        for call in mock.call_args_list
    ]


@pytest.fixture
def service() -> HostedApplicationService:
    return HostedApplicationService(_HOST, "token")


def _download(service, headers: dict | None = None, body: bytes = b"zipbytes"):
    with patch(_REQUEST, side_effect=[_stream(body, 200, headers)]):
        return service.download_original(_APP_ID)


# --- The stream and its metadata ------------------------------------------------------------


def test_the_live_route_streams_with_the_default_timeout_and_no_write_headers():
    service = HostedApplicationService(_HOST, "token", client_marker="my-tool")
    with patch(_REQUEST, side_effect=[_stream(b"x")]) as request:
        service.download_original(_APP_ID)

    call = request.call_args
    assert call.kwargs["method"] == "GET"
    assert call.kwargs["url"] == f"{_BASE}/{_APP_ID}/original"
    assert call.kwargs["stream"] is True
    assert call.kwargs["timeout"] == (10.0, 60.0)
    headers = {key.lower() for key in call.kwargs["headers"]}
    assert not headers & {"idempotency-key", "x-codemie-client", "if-match"}


def test_a_version_route_and_a_custom_timeout_are_used():
    service = HostedApplicationService(_HOST, "token")
    with patch(_REQUEST, side_effect=[_stream(b"x")]) as request:
        service.download_original(_APP_ID, "ver 2", timeout=(1.0, 2.0))

    call = request.call_args
    assert call.kwargs["url"] == f"{_BASE}/{_APP_ID}/versions/ver%202/original"
    assert call.kwargs["timeout"] == (1.0, 2.0)


def test_the_headers_give_filename_type_and_length(service):
    download = _download(
        service,
        {
            "Content-Disposition": 'attachment; filename="site.zip"',
            "Content-Type": "application/zip",
            "Content-Length": "8",
        },
    )

    assert isinstance(download, HostedApplicationDownload)
    assert download.filename == "site.zip"
    assert download.content_type == "application/zip"
    assert download.content_length == 8
    assert codemie_sdk.HostedApplicationDownload is HostedApplicationDownload


def test_missing_headers_give_an_empty_type_and_no_name_or_length(service):
    download = _download(service)

    assert download.filename is None
    assert download.content_type == ""
    assert download.content_length is None


@pytest.mark.parametrize("length", ["abc", "-5", "1.5", ""])
def test_an_unusable_content_length_is_none(service, length):
    assert _download(service, {"Content-Length": length}).content_length is None


def test_the_extended_filename_is_decoded_and_reduced_to_a_base_name(service):
    download = _download(
        service,
        {
            "Content-Disposition": "attachment; filename*=UTF-8''..%2F..%2Fetc%2Fpasswd",
        },
    )

    assert download.filename == "passwd"


def test_the_extended_filename_wins_and_keeps_unicode(service):
    download = _download(
        service,
        {
            "Content-Disposition": "attachment; filename=\"plain.zip\"; filename*=UTF-8'en'%D1%81%D0%B0%D0%B9%D1%82.zip",
        },
    )

    assert download.filename == "сайт.zip"


def test_a_malformed_escape_falls_back_to_the_plain_filename(service):
    download = _download(
        service,
        {
            "Content-Disposition": "attachment; filename=\"plain.zip\"; filename*=UTF-8''%zz"
        },
    )

    assert download.filename == "plain.zip"


def test_a_backslash_path_is_reduced_and_a_quoted_name_unescapes_quotes(service):
    assert (
        _download(
            service, {"Content-Disposition": 'attachment; filename="..\\dir\\a.zip"'}
        ).filename
        == "a.zip"
    )
    assert (
        _download(
            service, {"Content-Disposition": 'attachment; filename="a\\"b.zip"'}
        ).filename
        == 'a"b.zip'
    )


@pytest.mark.parametrize(
    "disposition",
    [
        "attachment; filename*=UTF-8''",
        "attachment; filename=.",
        "attachment; filename=..",
        'attachment; filename="../"',
        "attachment",
    ],
)
def test_an_empty_or_dot_name_gives_no_filename(service, disposition):
    assert _download(service, {"Content-Disposition": disposition}).filename is None


def test_the_body_is_read_in_chunks_through_iter_content_and_then_closed(service):
    download = _download(service, body=b"abcdefghij")

    assert list(download.iter_content(chunk_size=4)) == [b"abcd", b"efgh", b"ij"]
    assert download._response.close_calls == 1


def test_with_closes_the_response(service):
    with _download(service) as download:
        raw = download._response.raw
        assert raw.closed is False

    assert raw.closed is True


def test_close_closes_the_response(service):
    download = _download(service)
    download.close()

    assert download._response.raw.closed is True


# --- Refusals --------------------------------------------------------------------------------


def test_a_busy_refusal_carries_retry_after(service):
    with patch(
        _REQUEST,
        side_effect=[_refusal("DOWNLOADS_BUSY", 503, {"Retry-After": "5"})],
    ):
        with pytest.raises(ServiceBusyError) as raised:
            service.download_original(_APP_ID)

    assert raised.value.retry_after == 5


def test_a_streamed_403_account_refusal_is_typed_and_closed(service):
    refusal = _refusal("ACCOUNT_NOT_SUPPORTED", 403)
    with patch(_REQUEST, side_effect=[refusal]):
        with pytest.raises(AccountNotSupportedError):
            service.download_original(_APP_ID)

    assert refusal.raw.closed is True


def test_a_non_json_refusal_over_64_kib_is_classified_by_status_and_bounded(service):
    refusal = _stream(b"<html>" + b"x" * 200_000, 500)
    with patch(_REQUEST, side_effect=[refusal]):
        with pytest.raises(HostedAppError) as raised:
            service.download_original(_APP_ID)

    assert raised.value.status_code == 500
    assert type(raised.value) is HostedAppError
    assert refusal.raw.read_to <= 64 * 1024
    assert refusal.raw.closed is True


# --- The 404 classifier -----------------------------------------------------------------------


def _not_found():
    return _refusal("NOT_FOUND", 404)


def test_an_unreadable_application_stays_not_found_with_the_404_as_cause(service):
    with patch(
        _REQUEST, side_effect=[_not_found(), _answer({"error": {}}, 404)]
    ) as request:
        with pytest.raises(HostedAppNotFoundError) as raised:
            service.download_original(_APP_ID)

    assert type(raised.value) is HostedAppNotFoundError
    assert isinstance(raised.value.__cause__, HostedAppNotFoundError)
    assert raised.value.__cause__.status_code == 404
    assert _sent(request) == [("GET", f"/{_APP_ID}/original"), ("GET", f"/{_APP_ID}")]


def test_an_app_read_without_the_write_ability_is_not_a_manager(service):
    app = {**_APP, "user_abilities": ["read"]}
    with patch(_REQUEST, side_effect=[_not_found(), _answer(app)]) as request:
        with pytest.raises(NotManagerError) as raised:
            service.download_original(_APP_ID)

    assert raised.value.status_code == 404
    assert len(request.call_args_list) == 2


@pytest.mark.parametrize(
    ("app_state", "error_class"),
    [
        ({"has_active_version": False, "can_download_live": False}, NoLiveVersionError),
        ({"can_download_live": False}, VersionNotDownloadableError),
        ({"can_download_live": True}, HostedAppNotFoundError),
    ],
)
def test_a_person_allowed_to_download_gets_the_reason_of_the_live_404(
    service, app_state, error_class
):
    app = {**_APP, "user_abilities": ["read"], **app_state}
    with patch(_REQUEST, side_effect=[_not_found(), _answer(app)]) as request:
        with pytest.raises(HostedAppNotFoundError) as raised:
            service.download_original(_APP_ID)

    assert type(raised.value) is error_class
    # Versions are shown to managers only, so none is read.
    assert _sent(request) == [("GET", f"/{_APP_ID}/original"), ("GET", f"/{_APP_ID}")]


def test_a_person_allowed_to_download_is_not_a_manager_on_a_version_route(service):
    app = {**_APP, "user_abilities": ["read"], "can_download_live": True}
    with patch(_REQUEST, side_effect=[_not_found(), _answer(app)]):
        with pytest.raises(NotManagerError):
            service.download_original(_APP_ID, "ver-2")


def test_a_writer_whose_app_read_has_no_etag_is_classified_further(service):
    app = {**_APP, "etag": None, "has_active_version": False}
    with patch(_REQUEST, side_effect=[_not_found(), _answer(app)]):
        with pytest.raises(NoLiveVersionError):
            service.download_original(_APP_ID)


def test_no_active_version_on_the_live_route_is_no_live_version(service):
    app = {**_APP, "has_active_version": False}
    with patch(_REQUEST, side_effect=[_not_found(), _answer(app)]):
        with pytest.raises(NoLiveVersionError):
            service.download_original(_APP_ID)


def test_no_active_version_on_a_version_route_reads_that_version_instead(service):
    app = {**_APP, "has_active_version": False}
    version = {"id": "ver-2", "sequence": 2, "validation_state": "failed"}
    with patch(
        _REQUEST, side_effect=[_not_found(), _answer(app), _answer(version)]
    ) as request:
        with pytest.raises(VersionNotDownloadableError):
            service.download_original(_APP_ID, "ver-2")

    assert _sent(request)[-1] == ("GET", f"/{_APP_ID}/versions/ver-2")


@pytest.mark.parametrize(
    "version",
    [
        {"validation_state": "failed"},
        {"validation_state": "canceled"},
        {"validation_state": "rejected"},
        {"validation_state": "ready", "security_state": "blocked"},
        {"validation_state": "ready", "can_download": False},
    ],
)
def test_a_version_that_cannot_be_downloaded_is_named(service, version):
    body = {"id": "ver-9", "sequence": 1, **version}
    with patch(
        _REQUEST, side_effect=[_not_found(), _answer(_APP_ACTIVE), _answer(body)]
    ) as request:
        with pytest.raises(VersionNotDownloadableError):
            service.download_original(_APP_ID)

    # The live route reads the version the application points at.
    assert _sent(request)[-1] == ("GET", f"/{_APP_ID}/versions/ver-9")


def test_a_failed_version_lookup_keeps_the_plain_404_with_the_cause(service):
    with patch(
        _REQUEST,
        side_effect=[_not_found(), _answer(_APP_ACTIVE), _answer({"error": {}}, 500)],
    ):
        with pytest.raises(HostedAppNotFoundError) as raised:
            service.download_original(_APP_ID)

    assert type(raised.value) is HostedAppNotFoundError
    assert raised.value.__cause__.status_code == 404


def test_a_downloadable_version_leaves_the_plain_404(service):
    body = {"id": "ver-9", "sequence": 1, "validation_state": "ready"}
    with patch(
        _REQUEST, side_effect=[_not_found(), _answer(_APP_ACTIVE), _answer(body)]
    ):
        with pytest.raises(HostedAppNotFoundError) as raised:
            service.download_original(_APP_ID)

    assert type(raised.value) is HostedAppNotFoundError


def test_an_application_without_a_version_reads_only_the_application(service):
    with patch(_REQUEST, side_effect=[_not_found(), _answer(_APP)]) as request:
        with pytest.raises(HostedAppNotFoundError):
            service.download_original(_APP_ID)

    assert len(request.call_args_list) == 2
