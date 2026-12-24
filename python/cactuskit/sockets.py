"""
WebSockets. By default connect, every message and disconnect are ordinary calls:

    @cactuize(protocol=ApiProtocol.WS)
    def chat(event: SocketEvent):
        if event.type == "message":
            event.session["count"] = event.session.get("count", 0) + 1
            return f"{event.session['count']}: {event.message}"

With ``stateful=True`` one call has the whole connection, in an instance of its own:

    @cactuize(protocol=ApiProtocol.WS, stateful=True, resources=Resources(timeout="1h"))
    def chat(socket: Socket):
        for count, message in enumerate(socket, 1):
            socket.send(f"{count}: {message}")
"""

import json as _json
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Tuple, Union

Message = Union[str, bytes]


def check_close(code: int, reason: str) -> Tuple[int, str]:
    if code != 1000 and not 3000 <= code <= 4999 and code not in (1001, 1003, 1007, 1008, 1009, 1011):
        raise ValueError(f"{code} is not a code to close a WebSocket with: use 1000, or 4000 to 4999")
    if len(reason.encode("utf-8")) > 123:
        raise ValueError("the reason to close a WebSocket has 123 bytes at most")
    return code, reason


@dataclass
class SocketEvent:
    """
    What happened on a connection. ``type`` is "connect", "message" or "disconnect".
    What the function returns is sent to the client: ``str`` and ``bytes`` as they
    are, other values as JSON, nothing for None. At connect it may return a
    ``Response`` with a status of 400 or more, which refuses the connection.
    """
    type: str
    connection: str
    # str, or bytes of a binary message. None unless type is "message".
    message: Optional[Message] = None
    # What the connection remembers: any JSON object. It is kept when the call
    # succeeds, until the client leaves.
    session: Dict[str, Any] = field(default_factory=dict)
    params: Mapping[str, str] = field(default_factory=dict)
    # Of the client's request, at connect only. Header names are lower case.
    query: Mapping[str, str] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)
    # Set by close().
    closing: Optional[Tuple[int, str]] = None

    def json(self) -> Any:
        """The message, decoded."""
        return _json.loads(self.message)

    def close(self, code: int = 1000, reason: str = "") -> None:
        """Ends the connection, after what the function returns was sent."""
        self.closing = check_close(code, reason)


class Socket:
    """
    The connection of a stateful function. The client is only accepted at the first
    ``accept``, ``send`` or ``receive``: until then the function can return a
    ``Response`` with a status of 400 or more instead.

    A loop over the socket ends when the client leaves. In async code, use
    ``async for`` and ``await socket.receive_async()``.
    """

    def __init__(self, link, connection: str, params=None, query=None, headers=None):
        self._link = link  # the platform's side
        self.connection = connection
        self.params: Mapping[str, str] = params or {}
        self.query: Mapping[str, str] = query or {}
        self.headers: Mapping[str, str] = headers or {}

    @property
    def closed(self) -> Optional[Tuple[int, str]]:
        """The code and the reason of the end, None while the connection is open."""
        return self._link.closed

    def accept(self) -> None:
        self._link.accept()

    def send(self, message: Any) -> None:
        """Sends ``str`` and ``bytes`` as they are, other values as JSON."""
        self._link.send(message if isinstance(message, (str, bytes)) else _json.dumps(message))

    def receive(self) -> Optional[Message]:
        """Waits for a message. None when the client left."""
        return self._link.receive()

    async def receive_async(self) -> Optional[Message]:
        return await self._link.receive_async()

    def close(self, code: int = 1000, reason: str = "") -> None:
        """Ends the connection when the function returns. Nothing is received any more."""
        self._link.close(*check_close(code, reason))

    def __iter__(self):
        return self

    def __next__(self) -> Message:
        message = self.receive()
        if message is None:
            raise StopIteration
        return message

    def __aiter__(self):
        return self

    async def __anext__(self) -> Message:
        message = await self.receive_async()
        if message is None:
            raise StopAsyncIteration
        return message
