import unittest

from cactuskit import (ApiMethod, HttpStatus, Optimize, Resources, cactuize,
                       cactuize_controller, graphql, http, kafka, scoped)


class CactuizeTest(unittest.TestCase):
    def test_legacy_usage_still_works(self):
        @cactuize(method=ApiMethod.POST)
        def hello(name="world"):
            return {"hello": name}

        self.assertTrue(hello._is_declared)
        self.assertEqual(hello(name="x").get_payload(), {"hello": "x"})
        self.assertEqual(hello._cactus["spec"]["entries"],
                         [{"kind": "http", "params": {"method": "POST", "path": "/"}}])

    def test_declarative_metadata(self):
        @cactuize(
            triggers=[http("POST", "/"), graphql(mutation="createOrder")],
            resources=Resources(memory="512Mi", pin=("timeout",)),
            warm=2, isolation="microvm", network=scoped(functions=["Billing.*"]),
            optimize=Optimize("auto"), renamed_from="Orders.make",
        )
        def create(order):
            return {"ok": True}

        spec = create._cactus["spec"]
        self.assertEqual([e["kind"] for e in spec["entries"]], ["http", "graphql"])
        self.assertEqual(spec["network"]["mode"], "scoped")
        self.assertEqual(spec["optimize"], {"mode": "auto"})
        self.assertEqual(spec["renamed_from"], "Orders.make")
        self.assertEqual(spec["warm"], 2)

    def test_controller_and_methods(self):
        with self.assertWarns(DeprecationWarning):
            former = cactuize_controller(prefix="orders", middlewares=["auth"], isolation="pod")

        @former
        class Orders:
            @cactuize(entries=[http("POST", "/")])
            def create(self, order):
                return {"id": 1}

        self.assertEqual(Orders._cactus_controller["name"], "Orders")
        self.assertEqual(Orders._cactus_controller["prefix"], "orders")
        self.assertEqual(Orders._cactus_controller["middlewares"], ["auth"])
        res = Orders().create(order={"a": 1})
        self.assertEqual(res.get_status_code(), HttpStatus.HTTP_OK)

    def test_controller_default_prefix(self):
        @cactuize
        class Billing: ...

        self.assertEqual(Billing._cactus_controller["prefix"], "billing")

    def test_any_json_value(self):
        for value in ({"a": [1]}, [1, 2], "x", 3, 1.5, True, None):
            @cactuize()
            def fn():
                return value

            self.assertEqual(fn().get_payload(), value)
            self.assertIsInstance(fn().get_payload_hash(), int)

        @cactuize()
        def bad():
            return object()

        with self.assertRaises(TypeError):
            bad()

    def test_input_that_does_not_fit_is_a_400(self):
        @cactuize()
        def fn(x):
            return {}

        self.assertEqual(int(fn().get_status_code()), 400)

    def test_errors_of_the_function_are_not_shown(self):
        @cactuize()
        def fn():
            raise TypeError("secret detail")

        with self.assertRaises(TypeError):  # the shim answers a generic 500
            fn()

    def test_reserved_options_warn(self):
        with self.assertWarnsRegex(FutureWarning, "isolation, kafka triggers"):
            cactuize(triggers=[kafka("t")], isolation="pod")

    def test_removed_options(self):
        for name in ("exits", "then", "pre", "post"):
            with self.assertRaisesRegex(TypeError, "removed"):
                cactuize(**{name: ["x"]})
        with self.assertRaisesRegex(TypeError, "unexpected"):
            cactuize(colour="red")

    def test_entries_is_the_former_name(self):
        fn = cactuize(entries=[http("GET", "/x")])(lambda: 1)
        self.assertEqual(fn._cactus["spec"]["entries"][0]["params"]["path"], "/x")
        with self.assertRaisesRegex(TypeError, "former name"):
            cactuize(entries=[http("GET")], triggers=[http("GET")])
        with self.assertRaisesRegex(TypeError, "empty"):
            cactuize(triggers=[])

    def test_without_parentheses(self):
        @cactuize
        def ping():
            return "pong"

        self.assertEqual(ping().get_payload(), "pong")

    def test_class(self):
        allowed = []

        @cactuize(prefix="admin", visibility="private", auth=lambda: allowed, warm=1, scopes=["a"], attributes={"x": 1})
        class Admin:
            @cactuize()
            def get(self, id):
                return id

            @cactuize(auth=lambda: True)
            def own(self):
                return "own"

            def helper(self):
                return "not a function of Cactus"

        spec = Admin._cactus_controller
        self.assertEqual((spec["prefix"], spec["visibility"], spec["warm"], spec["scopes"], spec["attributes"], spec["auth"]),
                         ("admin", ["private"], 1, ["a"], {"x": 1}, True))
        self.assertEqual(int(Admin().get(id=1).get_status_code()), 401)
        self.assertEqual(Admin().own().get_payload(), "own")
        allowed.append(1)
        self.assertEqual(Admin().get(id=1).get_payload(), 1)

    def test_options_on_the_wrong_side(self):
        with self.assertRaisesRegex(TypeError, "cache, triggers: for the methods"):
            cactuize(triggers=[http("GET")], cache="5m")(type("A", (), {}))
        with self.assertRaisesRegex(TypeError, "prefix= is for classes"):
            cactuize(prefix="a")(lambda: 1)

    def test_async_auth_of_a_class_needs_async_methods(self):
        async def check():
            return True

        class A:
            @cactuize()
            def get(self): ...

        with self.assertRaisesRegex(TypeError, "async"):
            cactuize(auth=check)(A)

    def test_auth_of_a_class_needs_a_platform_that_runs_it(self):
        import os
        from unittest import mock

        with mock.patch.dict(os.environ, {"CACTUS_TARGET": "a:b", "CACTUS_SHIM_FEATURES": "middlewares"}):
            with self.assertRaisesRegex(RuntimeError, "class-auth"):
                cactuize(auth=lambda: True)(type("A", (), {}))

    def test_old_import_paths(self):
        from cactuskit import cactuskit, spec

        self.assertIs(cactuskit.cactuize, cactuize)
        self.assertIs(spec.http, http)


if __name__ == "__main__":
    unittest.main()
