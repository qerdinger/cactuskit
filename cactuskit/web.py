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
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union
from urllib.parse import parse_qs

Body = Union[bytes, str, dict, list, None]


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
    """
    body: Body = None
    status: int = 200
    headers: Optional[Mapping[str, str]] = None

    # How the platform shim recognises a raw response without importing us.
    _cactus_raw = True

    def encode(self) -> Tuple[int, Dict[str, str], bytes]:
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
