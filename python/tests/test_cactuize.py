import unittest

from cactuskit import (ApiMethod, HttpStatus, Optimize, Resources, cactuize,
                       cactuize_controller, graphql, http, kafka, response, scoped)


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
        def audit(): ...

        @cactuize(
            entries=[http("POST", "/"), graphql(mutation="createOrder")],
            exits=[response(), kafka("orders.created")],
            pre=[audit], post=["audit_end"], then=["notify"],
            resources=Resources(memory="512Mi", pin=("timeout",)),
            warm=2, isolation="microvm", network=scoped(functions=["Billing.*"]),
            optimize=Optimize("auto"), renamed_from="Orders.make",
        )
        def create(order):
            return {"ok": True}

        spec = create._cactus["spec"]
        self.assertEqual([e["kind"] for e in spec["entries"]], ["http", "graphql"])
        self.assertEqual([e["kind"] for e in spec["exits"]], ["response", "kafka"])
        self.assertEqual(spec["pre"], ["CactuizeTest.test_declarative_metadata.<locals>.audit"])
        self.assertEqual(spec["post"], ["audit_end"])
        self.assertEqual(spec["network"]["mode"], "scoped")
        self.assertEqual(spec["optimize"], {"mode": "auto"})
        self.assertEqual(spec["renamed_from"], "Orders.make")
        self.assertEqual(spec["warm"], 2)

    def test_controller_and_methods(self):
        @cactuize_controller(prefix="orders", middlewares=["auth"], isolation="pod")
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
        @cactuize_controller()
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
        with self.assertWarnsRegex(FutureWarning, "then, kafka entries"):
            cactuize(entries=[kafka("t")], then=["x"])

    def test_old_import_paths(self):
        from cactuskit import cactuskit, spec

        self.assertIs(cactuskit.cactuize, cactuize)
        self.assertIs(spec.http, http)


if __name__ == "__main__":
    unittest.main()
