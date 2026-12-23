"""Server-Sent Events client for assistant and workflow runs."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Literal

import requests

from .exceptions import (
    SseAuthenticationError,
    SseForbiddenError,
    SseNetworkError,
    SseNotFoundError,
    SseStreamError,
)
from .utils import ApiRequestHandler

# About three keepalives. Not measured against the idle time of any proxy.
DEFAULT_READ_TIMEOUT = 45.0

_DONE = "[DONE]"
_MAX_ERROR_BODY = 500
_NETWORK_ERRORS = (
    requests.ConnectionError,
    requests.Timeout,
    requests.exceptions.ChunkedEncodingError,
    requests.exceptions.ContentDecodingError,
)
_ERRORS_BY_STATUS: dict[int, type[SseStreamError]] = {
    401: SseAuthenticationError,
    403: SseForbiddenError,
    404: SseNotFoundError,
}

EndedBy = Literal["done", "nothing_to_replay", "eof"]


@dataclass(frozen=True)
class SseEvent:
    """One SSE frame: its event name, id and parsed data."""

    event: str
    id: str | None
    data: Any


_LINE_END = re.compile(rb"\r\n|\r|\n")


def _split_lines(chunks: Iterable[bytes]) -> Iterator[bytes]:
    """Split byte chunks into lines on CR, LF or CRLF only, as soon as a line is complete.

    Never ``str.splitlines``, so U+2028 and U+0085 stay inside a payload. A trailing CR is held
    back until the next chunk shows whether an LF follows it.
    """
    pending = b""
    for chunk in chunks:
        pending += chunk
        held = pending.endswith(b"\r")
        parts = _LINE_END.split(pending[:-1] if held else pending)
        pending = parts.pop() + (b"\r" if held else b"")
        yield from parts
    pending = pending.rstrip(b"\r")
    if pending:
        yield pending


def _parse_data(raw: str) -> Any:
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def _read_frames(lines: Iterable[bytes]) -> Iterator[tuple[str, str | None, str]]:
    """Yield ``(event, id, raw_data)`` per frame from byte lines.

    Lines are split by the caller on bytes, never ``str.splitlines``, so U+2028 and U+0085
    inside a JSON payload do not break a frame. A frame cut off by the end of the body is dropped.
    """
    name: str | None = None
    event_id: str | None = None
    data: list[str] = []
    for raw in lines:
        line = raw.decode("utf-8", errors="replace")
        if line:
            field, _, value = line.partition(":")
            value = value[1:] if value.startswith(" ") else value
            if field == "event":
                name = value
            elif field == "id":
                event_id = value or None  # an empty id carries nothing to resume from
            elif field == "data":
                data.append(value)
            continue
        if name is not None or data:
            yield name or "message", event_id, "\n".join(data)
        elif event_id is not None:
            yield "message", event_id, ""
        name, event_id, data = None, None, []


class SseStream:
    """Iterator over the events of an SSE response.

    Attributes:
        last_event_id: Id of the latest frame that carried one; pass it to resume
        execution_id: First ``workflow_execution_id`` seen in an event payload
        done: True once ``[DONE]`` ended the stream
        ended_by: ``"done"``, ``"nothing_to_replay"``, ``"eof"``, or None while open
    """

    def __init__(self, response: requests.Response):
        self._response = response
        self._frames = _read_frames(self._byte_lines())
        self.last_event_id: str | None = None
        self.execution_id: str | None = None
        self.ended_by: EndedBy | None = None
        self._failure: SseNetworkError | None = None

    @property
    def done(self) -> bool:
        return self.ended_by == "done"

    def _byte_lines(self) -> Iterator[bytes]:
        try:
            # chunk_size=None yields data as it arrives; the default 512 bytes would buffer.
            yield from _split_lines(self._response.iter_content(chunk_size=None))
        except _NETWORK_ERRORS as exc:
            self.close()
            raise SseNetworkError(f"SSE connection lost: {exc}") from exc

    def __iter__(self) -> SseStream:
        return self

    def __next__(self) -> SseEvent:
        if self._failure is not None:
            raise self._failure
        while self.ended_by is None:
            try:
                name, event_id, raw = next(self._frames)
            except SseNetworkError as exc:
                self._failure = exc
                raise
            except StopIteration:
                self._end("eof")
                break
            if event_id is not None:
                self.last_event_id = event_id
            if raw == _DONE:
                self._end("done")
                break
            if name == "message" and not raw:
                continue  # id-only frame: it only moved last_event_id
            event = SseEvent(name, event_id, _parse_data(raw))
            self._track_execution(event)
            if name == "nothing_to_replay":
                self._end("nothing_to_replay")
            return event
        raise StopIteration

    def _track_execution(self, event: SseEvent) -> None:
        if self.execution_id is None and isinstance(event.data, dict):
            found = event.data.get("workflow_execution_id")
            if found:
                self.execution_id = str(found)

    def _end(self, reason: EndedBy) -> None:
        self.ended_by = reason
        self.close()

    def close(self) -> None:
        """Release the connection. Safe to call more than once."""
        self._response.close()

    def __enter__(self) -> SseStream:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


def sse_headers(
    last_event_id: str | None = None, extra: dict[str, str] | None = None
) -> dict[str, str]:
    """Request headers for an SSE call; ``Last-Event-ID`` only when an id is given."""
    headers = {k: v for k, v in (extra or {}).items() if k.lower() != "accept"}
    headers["Accept"] = "text/event-stream"
    if last_event_id:
        headers["Last-Event-ID"] = last_event_id
    return headers


def _error_detail(failed: requests.Response | None) -> str:
    """Bounded body text of a failed response, closing it; empty when unreadable."""
    if failed is None:
        return ""
    try:
        body = failed.text[:_MAX_ERROR_BODY]
    except Exception:  # noqa: BLE001 - detail is best effort
        body = ""
    finally:
        failed.close()
    return f": {body}" if body else ""


def open_sse_stream(
    api: ApiRequestHandler,
    method: str,
    endpoint: str,
    *,
    json_data: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: float | tuple[float, float] | None = DEFAULT_READ_TIMEOUT,
) -> SseStream:
    """Send the request now and return the stream of its events.

    An error status raises here, before any event is read.

    Raises:
        SseAuthenticationError: 401
        SseForbiddenError: 403
        SseNotFoundError: 404
        SseStreamError: any other error status
        SseNetworkError: the connection failed or timed out
    """
    try:
        response = api.request(
            method,
            endpoint,
            requests.Response,
            json_data=json_data,
            params=params,
            stream=True,
            extra_headers=extra_headers,
            timeout=timeout,
        )
    except requests.HTTPError as exc:
        failed = exc.response
        status = getattr(failed, "status_code", None)
        detail = _error_detail(failed)
        error_class = _ERRORS_BY_STATUS.get(status, SseStreamError)
        raise error_class(f"{exc}{detail}", status_code=status) from exc
    except _NETWORK_ERRORS as exc:
        raise SseNetworkError(f"SSE connection failed: {exc}") from exc
    return SseStream(response)
