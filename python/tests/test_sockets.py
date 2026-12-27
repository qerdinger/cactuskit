"""What a WebSocket function declares, and the objects it gets."""
import asyncio
import unittest

from cactuskit import ApiProtocol, Request, Socket, SocketEvent, cactuize, http, parallel, websocket


class Link:
    """The platform's side of a Socket, with the messages to receive."""

    def __init__(self, *messages):
        self.messages, self.sent, self.closed = list(messages), [], None

    def accept(self):
        self.sent.append("accept")

    def send(self, message):
        self.sent.append(message)

    def receive(self):
        return self.messages.pop(0) if self.messages and not self.closed else None

    async def receive_async(self):
        return self.receive()

    def close(self, code, reason):
        self.closed = (code, reason)


class DeclarationTest(unittest.TestCase):
    def test_refused(self):
        def fn(event):
            ...

        def check(request):
            ...

        for message, options in {
            "stateful": {"stateful": True},
            "no other triggers": {"triggers": [websocket("/"), http("GET", "/")]},
            "middlewares": {"protocol": ApiProtocol.WS, "middlewares": [parallel(check)]},
        }.items():
            with self.subTest(message), self.assertRaisesRegex(TypeError, message):
                cactuize(**options)(fn)

        def request(request: Request):
            ...

        def two(a, b):
            ...

        for wrong in (request, two, lambda: None):
            with self.assertRaisesRegex(TypeError, "one argument"):
                cactuize(protocol=ApiProtocol.WS)(wrong)

    def test_direct_call(self):
        @cactuize(protocol=ApiProtocol.WS)
        def count(event: SocketEvent):
            event.session["n"] = event.session.get("n", 0) + 1
            return b"\x00"

        event = SocketEvent("message", "c1", "hi")
        self.assertEqual(count(event), b"\x00")
        self.assertEqual(event.session, {"n": 1})


class SocketTest(unittest.TestCase):
    def test_loop(self):
        link = Link("a", b"\xff")
        socket = Socket(link, "c1")
        self.assertEqual(list(socket), ["a", b"\xff"])
        socket.send({"n": 1})
        socket.send(b"\x00")
        self.assertEqual(link.sent, ['{"n": 1}', b"\x00"])

    def test_async_loop(self):
        async def read():
            return [m async for m in Socket(Link("a", "b"), "c1")]

        self.assertEqual(asyncio.run(read()), ["a", "b"])

    def test_close(self):
        socket = Socket(Link("a"), "c1")
        socket.close(4001, "enough")
        self.assertEqual((socket.closed, socket.receive()), ((4001, "enough"), None))
        for wrong in ((1006, ""), (200, ""), (1000, "é" * 62)):
            with self.assertRaises(ValueError):
                socket.close(*wrong)

    def test_event(self):
        event = SocketEvent("message", "c1", '{"a": 1}')
        event.close(reason="bye")
        self.assertEqual((event.json(), event.closing), ({"a": 1}, (1000, "bye")))


if __name__ == "__main__":
    unittest.main()
