"""Unit tests for the SSE frame reader, SseStream and open_sse_stream."""

import json
from unittest.mock import MagicMock

import pytest
import requests

from codemie_sdk.exceptions import (
    SseAuthenticationError,
    SseForbiddenError,
    SseNetworkError,
    SseNotFoundError,
    SseStreamError,
)
from codemie_sdk.streaming import (
    DEFAULT_READ_TIMEOUT,
    SseEvent,
    SseStream,
    open_sse_stream,
)


class FakeResponse:
    """A requests.Response stand-in that yields byte lines and tracks close()."""

    def __init__(self, lines, error=None):
        self._lines = lines
        self._error = error
        self.closed = False
        self.status_code = 200

    def iter_content(self, *args, **kwargs):
        yield from (line + b"\n" for line in self._lines)
        if self._error:
            raise self._error

    def close(self):
        self.closed = True


def _lines(text: str) -> list[bytes]:
    return text.encode("utf-8").split(b"\n")


def _stream(text: str, error=None) -> tuple[SseStream, FakeResponse]:
    response = FakeResponse(_lines(text), error)
    return SseStream(response), response


def test_chat_completion_chunks_and_done():
    stream, response = _stream(
        'data: {"choices":[{"delta":{"content":"a"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"b"}}]}\n\n'
        "data: [DONE]\n\n"
    )
    events = list(stream)
    assert [e.event for e in events] == ["message", "message"]
    assert events[0].data["choices"][0]["delta"]["content"] == "a"
    assert stream.done and stream.ended_by == "done"
    assert response.closed


def test_named_typed_event_payload_unchanged():
    stream, _ = _stream('event: tool_call\nid: 7\ndata: {"a": 1}\n\ndata: [DONE]\n\n')
    (event,) = list(stream)
    assert event == SseEvent(event="tool_call", id="7", data={"a": 1})


def test_unknown_event_name_is_yielded():
    stream, _ = _stream("event: brand_new\ndata: x\n\ndata: [DONE]\n\n")
    (event,) = list(stream)
    assert event.event == "brand_new"
    assert event.data == "x"


def test_error_event_is_yielded_as_is():
    stream, _ = _stream('event: error\ndata: {"m": "bad"}\n\n')
    (event,) = list(stream)
    assert event.event == "error"
    assert stream.ended_by == "eof"


def test_comments_and_unknown_fields_ignored():
    stream, _ = _stream(": keepalive\nretry: 100\nfoo: bar\ndata: hi\n\n")
    (event,) = list(stream)
    assert event.data == "hi"


def test_comment_only_frame_yields_nothing():
    stream, _ = _stream(": keepalive\n\n")
    assert list(stream) == []


def test_multiline_data_is_joined():
    stream, _ = _stream("data: line1\ndata: line2\n\n")
    (event,) = list(stream)
    assert event.data == "line1\nline2"


def test_unicode_line_separators_do_not_split_frame():
    payload = json.dumps({"t": "a b\u0085c"}, ensure_ascii=False)
    stream, _ = _stream(f"data: {payload}\n\n")
    (event,) = list(stream)
    assert event.data == {"t": "a b\u0085c"}


def test_done_not_yielded_and_later_frames_not_read():
    stream, _ = _stream("data: [DONE]\n\ndata: late\n\n")
    assert list(stream) == []
    assert stream.done


def test_nothing_to_replay_yielded_then_ends():
    stream, response = _stream("event: nothing_to_replay\ndata: {}\n\ndata: late\n\n")
    events = list(stream)
    assert [e.event for e in events] == ["nothing_to_replay"]
    assert stream.ended_by == "nothing_to_replay"
    assert not stream.done
    assert response.closed


@pytest.mark.parametrize("name", ["id_not_recognised", "replay_unavailable"])
def test_replay_notices_yielded_and_iteration_continues(name):
    stream, _ = _stream(f"event: {name}\ndata: {{}}\n\ndata: next\n\ndata: [DONE]\n\n")
    events = list(stream)
    assert [e.event for e in events] == [name, "message"]
    assert stream.ended_by == "done"


def test_eof_without_done():
    stream, _ = _stream("data: a\n\n")
    list(stream)
    assert stream.ended_by == "eof"
    assert not stream.done


def test_ended_by_none_before_end():
    stream, _ = _stream("data: a\n\ndata: b\n\n")
    next(stream)
    assert stream.ended_by is None


def test_last_event_id_tracks_frames():
    stream, _ = _stream("id: 1\ndata: a\n\nid: 2\ndata: b\n\ndata: c\n\n")
    assert stream.last_event_id is None
    next(stream)
    assert stream.last_event_id == "1"
    next(stream)
    assert stream.last_event_id == "2"


def test_execution_id_set_at_first_event_carrying_it():
    stream, _ = _stream(
        'data: {"x": 1}\n\n'
        'data: {"workflow_execution_id": "e1"}\n\n'
        'data: {"workflow_execution_id": "e2"}\n\n'
    )
    assert stream.execution_id is None
    next(stream)
    assert stream.execution_id is None
    next(stream)
    assert stream.execution_id == "e1"
    next(stream)
    assert stream.execution_id == "e1"


def test_mid_read_cut_raises_network_error_and_closes():
    stream, response = _stream(
        "data: a\n\n", error=requests.exceptions.ChunkedEncodingError("cut")
    )
    assert next(stream).data == "a"
    with pytest.raises(SseNetworkError):
        next(stream)
    assert response.closed


def test_read_timeout_raises_network_error():
    stream, _ = _stream("", error=requests.exceptions.ReadTimeout("slow"))
    with pytest.raises(SseNetworkError):
        list(stream)


def test_close_context_and_break_release_response():
    stream, response = _stream("data: a\n\ndata: b\n\n")
    stream.close()
    assert response.closed

    stream, response = _stream("data: a\n\ndata: b\n\n")
    with stream:
        pass
    assert response.closed

    stream, response = _stream("data: a\n\ndata: b\n\n")
    with stream as s:
        for _ in s:
            break
    assert response.closed


def _api(response=None, error=None) -> MagicMock:
    api = MagicMock()
    if error:
        api.request.side_effect = error
    else:
        api.request.return_value = response
    return api


def test_open_sse_stream_passes_request_arguments():
    response = FakeResponse([])
    api = _api(response)
    stream = open_sse_stream(
        api,
        "POST",
        "/v1/x",
        json_data={"a": 1},
        params={"p": 2},
        extra_headers={"Accept": "text/event-stream"},
    )
    assert isinstance(stream, SseStream)
    api.request.assert_called_once_with(
        "POST",
        "/v1/x",
        requests.Response,
        json_data={"a": 1},
        params={"p": 2},
        stream=True,
        extra_headers={"Accept": "text/event-stream"},
        timeout=DEFAULT_READ_TIMEOUT,
    )


def test_timeout_override_and_none_pass_through():
    api = _api(FakeResponse([]))
    open_sse_stream(api, "GET", "/v1/x", timeout=5)
    assert api.request.call_args.kwargs["timeout"] == 5
    open_sse_stream(api, "GET", "/v1/x", timeout=None)
    assert api.request.call_args.kwargs["timeout"] is None


@pytest.mark.parametrize(
    "status,cls",
    [
        (401, SseAuthenticationError),
        (403, SseForbiddenError),
        (404, SseNotFoundError),
        (429, SseStreamError),
        (500, SseStreamError),
    ],
)
def test_http_errors_map_by_status(status, cls):
    bad = FakeResponse([])
    bad.status_code = status
    api = _api(error=requests.HTTPError("nope", response=bad))
    with pytest.raises(cls) as info:
        open_sse_stream(api, "GET", "/v1/x")
    assert type(info.value) is cls
    assert info.value.status_code == status
    assert bad.closed


@pytest.mark.parametrize(
    "error",
    [
        requests.ConnectionError("down"),
        requests.Timeout("slow"),
        requests.exceptions.ChunkedEncodingError("cut"),
    ],
)
def test_connection_failures_raise_network_error(error):
    with pytest.raises(SseNetworkError):
        open_sse_stream(_api(error=error), "GET", "/v1/x")


def test_id_only_frame_moves_last_event_id_and_is_not_yielded():
    stream, _ = _stream("id: 5\n\ndata: a\n\ndata: [DONE]\n\n")
    (event,) = list(stream)
    assert event.data == "a"
    assert stream.last_event_id == "5"


def test_empty_id_does_not_reset_last_event_id():
    stream, _ = _stream("id: 5\ndata: a\n\nid:\ndata: b\n\ndata: [DONE]\n\n")
    list(stream)
    assert stream.last_event_id == "5"


def test_accept_header_replaces_caller_accept_case_insensitively():
    from codemie_sdk.streaming import sse_headers

    headers = sse_headers("", {"accept": "x/y", "X-A": "1"})
    assert headers == {"X-A": "1", "Accept": "text/event-stream"}


def test_content_decoding_error_is_wrapped_and_closed():
    stream, response = _stream(
        "data: a\n\n", error=requests.exceptions.ContentDecodingError("bad gzip")
    )
    with pytest.raises(SseNetworkError):
        list(stream)
    assert response.closed


def test_iterating_after_network_error_raises_again():
    stream, _ = _stream("data: a\n\n", error=requests.ConnectionError("x"))
    with pytest.raises(SseNetworkError):
        list(stream)
    with pytest.raises(SseNetworkError):
        next(stream)
    assert stream.ended_by is None


def test_invalid_utf8_does_not_raise():
    response = FakeResponse([b"data: \xff", b"", b"data: [DONE]", b""])
    (event,) = list(SseStream(response))
    assert "�" in event.data


def test_error_body_is_included_in_message():
    api = MagicMock()
    failed = MagicMock(status_code=500, text="boom detail")
    api.request.side_effect = requests.HTTPError("500 Server Error", response=failed)
    with pytest.raises(SseStreamError, match="boom detail"):
        open_sse_stream(api, "GET", "/x")
    failed.close.assert_called_once()


class _SlowResponse:
    """Sends frames one by one; like requests, buffers a chunk_size unless it is None."""

    def __init__(self, frames):
        self._frames = frames
        self.sent = 0
        self.closed = False

    def iter_content(self, chunk_size=1, **kwargs):
        buffered = b""
        for frame in self._frames:
            self.sent += 1
            if chunk_size is None:
                yield frame
                continue
            buffered += frame
            if len(buffered) >= chunk_size:
                yield buffered
                buffered = b""
        if buffered:
            yield buffered

    def iter_lines(self, chunk_size=512, **kwargs):
        for chunk in self.iter_content(chunk_size=chunk_size):
            yield from chunk.splitlines()

    def close(self):
        self.closed = True


def test_each_event_is_yielded_before_the_next_frame_is_sent():
    response = _SlowResponse(
        [b'data: {"n": 1}\n\n', b'data: {"n": 2}\n\n', b"data: [DONE]\n\n"]
    )
    stream = SseStream(response)
    assert next(stream).data == {"n": 1}
    assert response.sent == 1
    assert next(stream).data == {"n": 2}
    assert response.sent == 2


def test_crlf_split_across_chunks_does_not_add_a_blank_line():
    response = _SlowResponse(
        [b"data: a\r", b"\ndata: b\r\n\r", b"\n", b"data: [DONE]\r\n\r\n"]
    )
    (event,) = list(SseStream(response))
    assert event.data == "a\nb"
