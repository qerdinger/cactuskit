import asyncio
import unittest

from cactuskit import Response, ServerEvent, cactuize, events


class EventsTest(unittest.TestCase):
    def test_encoding(self):
        self.assertEqual(ServerEvent("a\nb\r\nc").encode(), "data: a\ndata: b\ndata: c\n\n")
        self.assertEqual(ServerEvent({"n": 1}, "tick", "7", 100).encode(), 'event: tick\nid: 7\nretry: 100\ndata: {"n":1}\n\n')
        with self.assertRaises(ValueError):  # it would forge another field
            ServerEvent("x", event="a\ndata: forged").encode()

    def test_a_function_that_yields(self):
        @cactuize()
        def count(to: int):
            for i in range(to):
                yield {"n": i}

        response = count(to=2)
        self.assertEqual(response.head(), (200, {"Content-Type": "text/event-stream"}))
        self.assertEqual(list(response.chunks), ['data: {"n":0}\n\n', 'data: {"n":1}\n\n'])

    def test_async(self):
        @cactuize()
        async def count():
            yield "a"

        async def collect():
            return [c async for c in (await count()).chunks]

        self.assertEqual(asyncio.run(collect()), ["data: a\n\n"])

    def test_response_in_parts(self):
        response = Response(iter(["a", b"b"]), 201, {"content-type": "text/csv"})
        self.assertEqual(response.encode(), (201, {"content-type": "text/csv"}, b"ab"))
        self.assertIsNone(Response(["a"]).chunks)  # a list is still JSON
        self.assertEqual(events([1], 202, {"X-A": "b"}).encode(), (202, {"Content-Type": "text/event-stream", "X-A": "b"}, b"data: 1\n\n"))


if __name__ == "__main__":
    unittest.main()
