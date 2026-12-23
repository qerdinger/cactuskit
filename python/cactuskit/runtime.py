"""
What the platform's shim uses to run a function. Not for user code.

A shim older or newer than this library must keep working, so names here are
only ever added.
"""

from .declare import run_auth  # noqa: F401
from .result import CactusResponse, to_response, unauthorized  # noqa: F401
from .sockets import Socket, SocketEvent  # noqa: F401
from .web import Request, Response, _current


def set_request(request: Request):
    """Makes request the one that ``cactuskit.context()`` returns."""
    _current.set(request)
