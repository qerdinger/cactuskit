"""
Call other functions, and Cactus itself:

    from cactuskit import cactus

    cactus.call("text-tools/prod/count", {"text": "hello"})
    cactus.call("count", {"text": "hello"})      # same project and environment

    cactus.enqueue("mail", {"to": "ada"})        # a queue, same environment; nobody waits

    for c in cactus.connections("chat"):         # open WebSockets, same environment
        cactus.send(c["id"], {"news": "hello"})

The function needs ``network="cactus"``. Cactus knows which function calls, and for
which user, from the pass it hands over with each call. The pass is sent to Cactus
and nowhere else.

These functions block. In ``async`` code, use ``await asyncio.to_thread(cactus.call, ...)``.
"""

import base64
import json as _json
import os
import urllib.error
import urllib.request
from datetime import timedelta
from typing import Any, Dict, List, Mapping, Optional, Union
from urllib.parse import quote, urlencode

__all__ = ["CactusError", "call", "connections", "disconnect", "enqueue", "request", "send"]

# The pass of the current call. The platform shim sets it; an instance serves one
# call at a time.
_pass: Optional[str] = None


class CactusError(Exception):
    """Cactus, or the function that was called, answered with an error."""

    def __init__(self, status: int, code: str, message: str, invocation: str = ""):
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message, self.invocation = status, code, message, invocation


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # following one could send the pass elsewhere


_opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))


def call(function: str, input: Optional[Mapping[str, Any]] = None, *, timeout: float = 30) -> Any:
    """Calls a function and returns its result."""
    return request("POST", _address(function), json=dict(input or {}), timeout=timeout)


def enqueue(queue: str, input: Optional[Mapping[str, Any]] = None, *, delay: Union[float, timedelta] = 0) -> str:
    """
    Puts work in a queue of the caller's own project and environment, and returns the id of the
    Run. It begins after ``delay``, in seconds. The function behind the queue acts for the
    function that calls this, not for its user.
    """
    seconds = delay.total_seconds() if isinstance(delay, timedelta) else delay
    return request("POST", "/runs", json={"queue": queue, "input": dict(input or {}), "delay": seconds})["id"]


def send_event(run: str, event: str, data: Any = None) -> None:
    """
    Sends an event to the Run of a workflow of the caller's own project and environment. The step
    that waits for it, now or later, gets ``data`` as its result.
    """
    request("POST", f"/runs/{quote(run, safe='')}/events/{quote(event, safe='')}", json=data, data=b"null")


def connections(function: Optional[str] = None) -> List[Dict[str, str]]:
    """
    The open WebSockets of the caller's own project and environment, of one function
    if it is named. Each has an ``id`` and a ``function``.
    """
    return request("GET", "/connections", query={"function": function} if function else None)["connections"]


def send(connection: str, message: Any) -> None:
    """Sends a message on a WebSocket: ``str`` and ``bytes`` as they are, other values as JSON.
    A connection that is gone is a CactusError with status 404."""
    if isinstance(message, bytes):
        body = {"data": base64.b64encode(message).decode("ascii")}
    else:
        body = {"text": message if isinstance(message, str) else _json.dumps(message)}
    request("POST", "/connections/" + quote(connection, safe=""), json=body)


def disconnect(connection: str, code: int = 1000, reason: str = "") -> None:
    """Closes a WebSocket."""
    request("DELETE", "/connections/" + quote(connection, safe=""), query={"code": str(code), "reason": reason})


def request(method: str, path: str, *, query: Optional[Mapping[str, str]] = None, json: Any = None,
            data: Optional[bytes] = None, headers: Optional[Mapping[str, str]] = None, timeout: float = 30) -> Any:
    """Sends a request to the Cactus API and returns the JSON it answers."""
    base = os.environ.get("CACTUS_API")
    if not base:
        raise RuntimeError('this function cannot reach Cactus: declare it with network="cactus"')
    if not path.startswith("/"):  # it would change the host
        raise ValueError(f"the path must start with /: {path!r}")
    url = base.rstrip("/") + path + (f"?{urlencode(query)}" if query else "")
    sent = {**(headers or {}), "Accept": "application/json"}
    if json is not None:
        data, sent["Content-Type"] = _json.dumps(json).encode("utf-8"), "application/json"
    if _pass:
        sent["X-Cactus-Token"] = _pass
    try:
        with _opener.open(urllib.request.Request(url, data, sent, method=method), timeout=timeout) as reply:
            body = reply.read()
    except urllib.error.HTTPError as e:
        with e:
            raise _error(e.code, e.read(), e.headers.get("X-Cactus-Invocation-Id") or "") from None
    return _json.loads(body) if body else None


def _address(function: str) -> str:
    parts = function.split("/")
    if len(parts) == 1:
        parts = ["-", "-", *parts]  # the caller's own project and environment
    elif len(parts) == 5:
        parts.insert(1, "preview")
    if len(parts) not in (3, 6) or not all(parts):
        raise ValueError(f"a function is named project/environment/function, not {function!r}")
    return "/call/" + "/".join(quote(p, safe="") for p in parts)


def _error(status: int, body: bytes, invocation: str) -> CactusError:
    code, message = "error", "the request failed"
    try:
        answer = _json.loads(body)
        error = answer.get("error") if isinstance(answer, dict) else None
        if isinstance(error, dict):
            code, message = str(error.get("code", code)), str(error.get("message", message))
        elif isinstance(error, str):
            message = error
    except ValueError:
        pass
    return CactusError(status, code, message, invocation)
