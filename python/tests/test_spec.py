import unittest

from cactuskit.spec import (Optimize, Resources, cli, cron, function, graphql,
                            http, kafka, response, scoped)


class SpecTest(unittest.TestCase):
    def test_http_normalizes_method(self):
        self.assertEqual(http("post", "/orders").to_dict(),
                         {"kind": "http", "params": {"method": "POST", "path": "/orders"}})

    def test_graphql_requires_exactly_one(self):
        with self.assertRaises(ValueError):
            graphql()
        with self.assertRaises(ValueError):
            graphql(query="a", mutation="b")
        self.assertEqual(graphql(mutation="createOrder").params, {"mutation": "createOrder"})

    def test_other_bindings(self):
        self.assertEqual(kafka("orders.in").params, {"topic": "orders.in"})
        self.assertEqual(cron("0 * * * *").kind, "cron")
        self.assertEqual(cli("orders create").params["command"], "orders create")
        self.assertEqual(response().kind, "response")
        self.assertEqual(function("Billing.charge").params, {"name": "Billing.charge"})

    def test_resources_to_dict_skips_unset(self):
        r = Resources(memory="512Mi", pin=("memory",))
        self.assertEqual(r.to_dict(), {"memory": "512Mi", "pin": ["memory"]})

    def test_optimize_validates_mode(self):
        self.assertEqual(Optimize().mode, "suggest")
        with self.assertRaises(ValueError):
            Optimize(mode="yolo")
        self.assertEqual(Optimize("auto", memory=("128Mi", "1Gi")).to_dict(),
                         {"mode": "auto", "memory": ["128Mi", "1Gi"]})

    def test_network(self):
        n = scoped(functions=["Billing.*"], hosts=["api.stripe.com:443"])
        self.assertEqual((n.mode, n.functions, n.hosts),
                         ("scoped", ("Billing.*",), ("api.stripe.com:443",)))


if __name__ == "__main__":
    unittest.main()
