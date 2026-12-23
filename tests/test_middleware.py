import asyncio
import os
import unittest
import warnings
from unittest import mock

from cactuskit import (Parallel, Request, Response, cactuize, cactuize_controller, context,
                       parallel)
from cactuskit.web import _current


def one(request, next):
    return next(request)


def two(request):
    return None


class AuthTest(unittest.TestCase):
    def test_refused_call_is_401_and_does_not_run(self):
        ran = []

        @cactuize(auth=lambda: False)
        def secret():
            ran.append(1)
            return {}

        res = secret()
        self.assertEqual(int(res.get_status_code()), 401)
        self.assertEqual(ran, [])

    def test_allowed(self):
        @cactuize(auth=lambda: True)
        def ok():
            return {"ok": True}

        self.assertEqual(ok().get_payload(), {"ok": True})

    def test_check_sees_the_request(self):
        @cactuize(auth=lambda request: request.headers.get("x-key") == "k")
        def ok():
            return {}

        for headers, status in (({"x-key": "k"}, 200), ({}, 401)):
            token = _current.set(Request(headers=headers))
            try:
                self.assertEqual(int(ok().get_status_code()), status)
            finally:
                _current.reset(token)

    def test_check_needing_a_request_fails_closed_without_one(self):
        @cactuize(auth=lambda request: True)
        def ok():
            return {}

        with self.assertRaises(RuntimeError):
            ok()

    def test_async_check_needs_async_function(self):
        async def check():
            return False

        with self.assertRaises(TypeError):
            @cactuize(auth=check)
            def sync():
                return {}

        @cactuize(auth=check)
        async def fn():
            return {}

        self.assertEqual(int(asyncio.run(fn()).get_status_code()), 401)


    def test_hidden_async_check_never_allows(self):
        class Check:  # not recognisable as async before it is called
            async def __call__(self):
                return False

        @cactuize(auth=Check())
        def fn():
            return {}

        with warnings.catch_warnings(), self.assertRaises(TypeError):
            warnings.simplefilter("ignore")  # the coroutine is never awaited
            fn()


class AsyncTest(unittest.TestCase):
    def test_async_function_is_awaited(self):
        @cactuize()
        async def hello(name="world"):
            await asyncio.sleep(0)
            return {"hello": name}

        self.assertEqual(asyncio.run(hello(name="x", extra=1)).get_payload(), {"hello": "x"})


class MiddlewareTest(unittest.TestCase):
    def test_metadata_is_flat_and_runtime_keeps_groups(self):
        @cactuize(middlewares=[parallel(two), one])
        def fn():
            return {}

        self.assertEqual(fn._cactus["spec"]["middlewares"], ["two", "one"])
        self.assertEqual(fn._cactus_runtime["middlewares"], (Parallel((two,)), one))

    def test_controller(self):
        @cactuize_controller(middlewares=[one])
        class C:
            ...

        self.assertEqual(C._cactus_middlewares, (one,))

    def test_invalid(self):
        for bad in (lambda: parallel(), lambda: parallel(two, two), lambda: parallel(parallel(two)),
                    lambda: cactuize(middlewares=[3])(two)):
            with self.assertRaises((TypeError, ValueError)):
                bad()

    def test_refuses_a_platform_that_would_skip_them(self):
        with mock.patch.dict(os.environ, {"CACTUS_TARGET": "app:fn"}):
            with self.assertRaises(RuntimeError):
                cactuize(middlewares=[one])(two)
            with self.assertRaises(RuntimeError):
                cactuize_controller(middlewares=[one])
            with mock.patch.dict(os.environ, {"CACTUS_SHIM_FEATURES": "middlewares"}):
                cactuize(middlewares=[one])(two)

    def test_context_outside_a_request(self):
        with self.assertRaises(RuntimeError):
            context()


if __name__ == "__main__":
    unittest.main()
