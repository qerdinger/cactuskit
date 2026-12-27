import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from cactuskit import Request, Run, cactuize, cactus, chain, cron, current_run, http, queue, runs, websocket


class RunsTest(unittest.TestCase):
    def test_destinations(self):
        @cactuize(triggers=[queue("mail")])
        def refund(): ...

        @cactuize(triggers=[cron("@daily")], on_error=[refund, "other", queue("alerts")], on_success=refund)
        def fn(): ...
        spec = fn._cactus["spec"]
        self.assertEqual([d["params"]["name"].split(".")[-1] for d in spec["on_error"]], ["refund", "other", "alerts"])
        self.assertEqual([d["kind"] for d in spec["on_error"] + spec["on_success"]], ["function", "function", "queue", "function"])

    def test_refused(self):
        def fn(): ...
        def raw(request: Request): ...
        for options, target in (({"on_error": [http("GET")]}, fn), ({"retries": -1}, fn), ({"retries": True}, fn),
                                ({"triggers": [queue("a")], "middlewares": [fn]}, fn), ({"triggers": [cron("@daily")]}, raw)):
            with self.subTest(options), self.assertRaises(TypeError):
                cactuize(**options)(target)

    def test_a_platform_without_runs(self):
        with mock.patch.dict("os.environ", {"CACTUS_TARGET": "a:b", "CACTUS_SHIM_FEATURES": "middlewares"}):
            with self.assertRaisesRegex(RuntimeError, "does not run runs"):
                cactuize(triggers=[cron("@daily")])

    def test_enqueue(self):
        with mock.patch.object(cactus, "request", return_value={"id": "r1"}) as sent:
            self.assertEqual(cactus.enqueue("mail", {"to": "ada"}, delay=timedelta(minutes=2)), "r1")
        sent.assert_called_once_with("POST", "/runs", json={"queue": "mail", "input": {"to": "ada"}, "delay": 120})

    def test_send_event(self):
        with mock.patch.object(cactus, "request") as sent:
            cactus.send_event("r1", "approval", {"by": "ada"})
        self.assertEqual(sent.call_args.args, ("POST", "/runs/r1/events/approval"))
        self.assertEqual(sent.call_args.kwargs["json"], {"by": "ada"})

    def test_chain(self):
        @cactuize()
        def fn(): ...
        self.assertEqual(chain(fn)._cactus["spec"]["workflow"]["steps"], [{"name": "fn", "call": "fn"}])
        for args, options in (((), {}), ((5,), {}), ((chain("a"),), {}), (("a",), {"triggers": [websocket()]}), (("a",), {"auth": fn})):
            with self.subTest((args, options)), self.assertRaises(TypeError):
                chain(*args, **options)
        with self.assertRaisesRegex(TypeError, "on the platform"):
            chain("a")()

    def test_current_run(self):
        self.assertIsNone(current_run())
        with mock.patch.object(runs, "_run", {"id": "r1", "attempt": 2, "scheduled_at": "2026-06-01T03:00:00Z"}):
            self.assertEqual(current_run(), Run("r1", 2, None, datetime(2026, 6, 1, 3, tzinfo=timezone.utc)))


if __name__ == "__main__":
    unittest.main()
