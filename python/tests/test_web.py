import unittest

from cactuskit import ApiMethod, Request, Response, cactuize, http


class RawHttpTest(unittest.TestCase):
    def test_request_functions_serve_everything_by_default(self):
        @cactuize()
        def web(request: Request):
            return Response(request.path, status=201)

        self.assertEqual(web._cactus["method"], ApiMethod.ANY)
        self.assertEqual(
            web._cactus["spec"]["entries"],
            [{"kind": "http", "params": {"method": "ANY", "path": "/{path...}", "request": "raw"}}],
        )
        result = web(request=Request(path="/a"))
        self.assertEqual((result.status, result.body), (201, "/a"))

    def test_explicit_triggers_are_marked_raw(self):
        @cactuize(triggers=[http("put", "/{id}")])
        def web(request: "Request"):
            return {}

        self.assertEqual(web._cactus["spec"]["entries"][0]["params"],
                         {"method": "PUT", "path": "/{id}", "request": "raw"})

    def test_other_functions_are_unchanged(self):
        @cactuize()
        def hello():
            return {}

        self.assertEqual(hello._cactus["spec"]["entries"],
                         [{"kind": "http", "params": {"method": "GET", "path": "/"}}])

    def test_request_helpers(self):
        r = Request(query_string="a=1&a=2&b=", body=b'{"k": 1}')
        self.assertEqual(r.query, {"a": ["1", "2"], "b": [""]})
        self.assertEqual(r.json(), {"k": 1})

    def test_response_encoding(self):
        self.assertEqual(Response({"a": 1}).encode(), (200, {"Content-Type": "application/json"}, b'{"a": 1}'))
        self.assertEqual(Response("hi", headers={"content-type": "text/html"}).encode()[1],
                         {"content-type": "text/html"})
        self.assertEqual(Response(status=204).encode(), (204, {}, b""))


if __name__ == "__main__":
    unittest.main()
