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

"""Unit tests for ``download_original`` and its coded refusals."""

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
    OriginalMissingError,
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


# --- Coded 404 refusals ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "error_class"),
    [
        ("NO_LIVE_VERSION", NoLiveVersionError),
        ("VERSION_NOT_DOWNLOADABLE", VersionNotDownloadableError),
    ],
)
def test_a_coded_404_raises_the_specific_class_with_one_request(
    service, code, error_class
):
    with patch(_REQUEST, side_effect=[_refusal(code, 404)]) as request:
        with pytest.raises(error_class) as raised:
            service.download_original(_APP_ID)

    assert type(raised.value) is error_class
    assert isinstance(raised.value, HostedAppNotFoundError)
    assert raised.value.code == code
    assert str(raised.value) == f"backend says {code}"
    assert _sent(request) == [("GET", f"/{_APP_ID}/original")]


def test_a_missing_original_is_not_reported_as_not_found(service):
    refusal = _refusal("ORIGINAL_MISSING", 503)
    with patch(_REQUEST, side_effect=[refusal]) as request:
        with pytest.raises(OriginalMissingError) as raised:
            service.download_original(_APP_ID)

    assert not isinstance(raised.value, HostedAppNotFoundError)
    assert raised.value.status_code == 503
    assert _sent(request) == [("GET", f"/{_APP_ID}/original")]


@pytest.mark.parametrize("code", ["NOT_FOUND", "SOMETHING_NEW", None])
def test_an_unknown_or_missing_code_on_404_stays_plain_not_found(service, code):
    refusal = _refusal(code, 404) if code else _stream(b"", 404)
    with patch(_REQUEST, side_effect=[refusal]) as request:
        with pytest.raises(HostedAppNotFoundError) as raised:
            service.download_original(_APP_ID, "ver-2")

    assert type(raised.value) is HostedAppNotFoundError
    assert len(request.call_args_list) == 1


def test_the_default_download_timeout_outlasts_a_slow_busy_answer(service):
    with patch.object(service, "_send", return_value=_stream(b"x")) as send:
        service.download_original(_APP_ID)

    connect, read = send.call_args.kwargs["timeout"]
    assert (connect, read) == (10.0, 60.0)
    assert read > 15
