import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from cactuskit import CactusError, cactuize, cactus


class Api(BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        Api.seen.append((self.path, self.headers.get("X-Cactus-Token"), self.rfile.read(size)))
        if self.path == "/away":
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        broken = self.path.endswith("/broken")
        self.send_response(404 if broken else 200)
        self.send_header("X-Cactus-Invocation-Id", "7")
        self.end_headers()
        self.wfile.write(b'{"error":{"code":"route_not_found","message":"no such route"}}' if broken else b'{"n": 3}')

    do_GET = do_POST

    def log_message(self, *_):
        pass


class PlatformTest(unittest.TestCase):
    def setUp(self):
        Api.seen = []
        self.server = HTTPServer(("127.0.0.1", 0), Api)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        env = {"CACTUS_API": f"http://127.0.0.1:{self.server.server_port}/", "http_proxy": "http://127.0.0.1:1"}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(cactus, "_pass", "cactp_x")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_call(self):
        for name, path in {
            "my shop/prod/Orders.create": "/call/my%20shop/prod/Orders.create",
            "count": "/call/-/-/count",
            "shop/acme/shop/12/count": "/call/shop/preview/acme/shop/12/count",
        }.items():
            self.assertEqual(cactus.call(name, {"a": "b"}), {"n": 3})
            self.assertEqual(Api.seen.pop(), (path, "cactp_x", b'{"a": "b"}'))

    def test_errors(self):
        with self.assertRaises(CactusError) as caught:
            cactus.call("shop/prod/broken")
        e = caught.exception
        self.assertEqual((e.status, e.code, e.invocation), (404, "route_not_found", "7"))
        for name in ("", "a/b", "a//b", "a/b/c/d"):
            with self.assertRaises(ValueError):
                cactus.call(name)

    def test_the_pass_only_goes_to_cactus(self):
        with self.assertRaises(CactusError) as caught:
            cactus.request("GET", "/away")
        self.assertEqual(caught.exception.status, 302)
        self.assertEqual(len(Api.seen), 1)
        with self.assertRaises(ValueError):
            cactus.request("GET", "@elsewhere/")

    def test_without_network(self):
        with mock.patch.dict(os.environ, clear=True), self.assertRaisesRegex(RuntimeError, "network"):
            cactus.call("count")

    def test_labels_were_replaced(self):
        with self.assertRaisesRegex(TypeError, "attributes"):
            cactuize(labels={"a": "b"})


if __name__ == "__main__":
    unittest.main()
