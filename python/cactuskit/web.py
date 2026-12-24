"""
Raw HTTP: a function with a parameter annotated ``Request`` receives the request
itself and, by default, serves every method and path below its name. Returning a
``Response`` chooses the status, headers and body.

    @cactuize()
    def web(request: Request):
        return Response(f"{request.method} {request.path}")
"""

import json
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, AsyncIterable, Dict, Iterable, List, Mapping, Optional, Tuple, Union
from urllib.parse import parse_qs

Body = Union[bytes, str, dict, list, None, Iterable[Union[str, bytes]], AsyncIterable[Union[str, bytes]]]


@dataclass(frozen=True)
class Request:
    """An HTTP request. Header names are lower case."""
    method: str = "GET"
    path: str = "/"
    query_string: str = ""
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = b""
    path_params: Mapping[str, str] = field(default_factory=dict)
    # Values middlewares leave for the function, such as the loaded user.
    state: Dict[str, Any] = field(default_factory=dict)

    @property
    def query(self) -> Dict[str, List[str]]:
        return parse_qs(self.query_string, keep_blank_values=True)

    def text(self) -> str:
        return self.body.decode("utf-8")

    def json(self):
        return json.loads(self.body)


@dataclass(frozen=True)
class Response:
    """
    An HTTP response. ``str`` is sent as text, ``dict`` and ``list`` as JSON,
    ``bytes`` as is. The platform does not forward Set-Cookie.

    A generator, or any other iterator of ``str`` and ``bytes``, sync or async, is
    sent part by part while it runs.
    """
    body: Body = None
    status: int = 200
    headers: Optional[Mapping[str, str]] = None

    # How the platform shim recognises a raw response without importing us.
    _cactus_raw = True

    @property
    def chunks(self):
        """The iterator behind a body that is sent in parts, None for other bodies."""
        parts = hasattr(self.body, "__next__") or hasattr(self.body, "__anext__")
        return self.body if parts else None

    def head(self) -> Tuple[int, Dict[str, str]]:
        """The status and headers of a response that is sent in parts."""
        headers = dict(self.headers or {})
        if not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = "text/plain; charset=utf-8"
        return int(self.status), headers

    def encode(self) -> Tuple[int, Dict[str, str], bytes]:
        if self.chunks is not None:
            if hasattr(self.body, "__anext__"):
                raise TypeError("an async body can only be sent in parts")
            return *self.head(), b"".join(p.encode("utf-8") if isinstance(p, str) else p for p in self.body)
        headers = dict(self.headers or {})
        if self.body is None:
            data, kind = b"", None
        elif isinstance(self.body, bytes):
            data, kind = self.body, "application/octet-stream"
        elif isinstance(self.body, str):
            data, kind = self.body.encode("utf-8"), "text/plain; charset=utf-8"
        else:
            data, kind = json.dumps(self.body).encode("utf-8"), "application/json"
        if kind and not any(k.lower() == "content-type" for k in headers):
            headers["Content-Type"] = kind
        return int(self.status), headers, data


@dataclass(frozen=True)
class ServerEvent:
    """
    One event of an event stream. ``data`` that is not a ``str`` is sent as JSON.
    Browsers hand ``id`` back in ``Last-Event-ID`` when they reconnect, after
    ``retry`` milliseconds.
    """
    data: Any = ""
    event: Optional[str] = None
    id: Optional[str] = None
    retry: Optional[int] = None

    def encode(self) -> str:
        out = []
        for name, value in (("event", self.event), ("id", self.id), ("retry", self.retry)):
            if value is None:
                continue
            if any(c in str(value) for c in "\r\n\0"):
                raise ValueError(f"the {name} of an event is a single line")
            out.append(f"{name}: {value}")
        data = self.data if isinstance(self.data, str) else json.dumps(self.data, separators=(",", ":"))
        out += [f"data: {line}" for line in data.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
        return "\n".join(out) + "\n\n"


def events(source, status: int = 200, headers: Optional[Mapping[str, str]] = None) -> Response:
    """
    An event stream (Server-Sent Events) of what ``source`` yields: ``ServerEvent``,
    text, or any JSON value. A function that yields does this by itself.
    """
    def encode(item):
        return (item if isinstance(item, ServerEvent) else ServerEvent(item)).encode()

    async def later():
        async for item in source:
            yield encode(item)

    body = later() if hasattr(source, "__aiter__") else (encode(item) for item in source)
    return Response(body, status, {"Content-Type": "text/event-stream", **(headers or {})})


_current: ContextVar[Request] = ContextVar("cactus_request")


def context() -> Request:
    """
    The request being served, for functions that take decoded input rather than
    the request itself: ``context().state["load_user"]``. For those, ``body`` is
    the input as JSON.
    """
    try:
        return _current.get()
    except LookupError:
        raise RuntimeError("cactuskit.context() is only available while a request is served") from None
