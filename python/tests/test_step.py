"""Replays of workflows: contract/replays, and what is about Python only."""
import asyncio
import json
import pathlib
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from cactuskit import Request, StepError, cactuize, step

CASES = pathlib.Path(__file__).parents[2] / "contract" / "replays" / "cases.json"


def order(id):
    p = step.call("charge", {"id": id}, retries=3)
    step.wait_for("approval", timeout="3d")
    try:
        step.call("ship", {"payment": p["id"]})
    except StepError as e:
        step.call("refund", {"why": e.code})
    return p["id"]


def together():
    a, b = step.start("resize", {"n": 1}), step.start("resize", {"n": 2})
    step.sleep(timedelta(hours=1))
    return [a.result(), b.result()]


def forgotten():
    step.start("audit")
    return "ok"


def stubborn():
    try:
        step.call("a")
    except:  # noqa: E722
        pass
    return "done"


def changed():
    step.call("b")
    return "done"


def round_of(fn, steps, **input):
    return step._replay(steps, lambda: {"status": 200, "payload": fn(**input)})


def done(name, result=None, kind="call"):
    return {"name": name, "kind": kind, "target": name, "state": "succeeded", "result": result}


class ReplayTest(unittest.TestCase):
    def test_contract(self):
        for case in json.loads(CASES.read_text()):
            fn = globals()[case["name"]]
            for i, r in enumerate(case["rounds"]):
                with self.subTest(case["name"], round=i):
                    got = round_of(fn, r["steps"], **({"id": "o1"} if fn is order else {}))
                    want = dict(r["reply"])
                    if want.get("error", {}).get("code") == "replay_mismatch":
                        got["error"].pop("message")
                    self.assertEqual({k: got.get(k) for k in want}, want)

    def test_nothing_goes_on_after_a_stop(self):
        def cleans():
            try:
                step.call("a")
            finally:
                step.call("z")
        self.assertEqual([s["name"] for s in round_of(cleans, [])["steps"]], ["a"])
        self.assertEqual([s["name"] for s in round_of(cleans, [done("a")])["steps"]], ["z"])

    def test_at_the_same_time(self):
        def threads():
            with ThreadPoolExecutor(2) as pool:
                return list(pool.map(lambda p: p.result(), [step.start("a", {"n": n}) for n in (1, 2)]))

        def tasks():
            async def main():
                async def one(n):
                    return step.call("a", {"n": n})
                return await asyncio.gather(one(1), one(2), return_exceptions=True)
            return asyncio.run(main())
        self.assertEqual(len(round_of(threads, [])["steps"]), 2)
        both = [done("a", 1), {**done("a_2", 2), "target": "a"}]
        self.assertEqual(round_of(threads, both)["payload"], [1, 2])
        self.assertTrue(round_of(tasks, [])["suspended"])
        self.assertEqual(round_of(tasks, both)["payload"], [1, 2])

    def test_other_errors_are_not_final(self):
        def broken():
            step.call("a")
            raise KeyError("x")
        self.assertTrue(round_of(broken, [])["suspended"])
        with self.assertRaises(KeyError):
            round_of(broken, [done("a")])

    def test_results_are_copies(self):
        def changes():
            p = step.start("a")
            p.result()["x"] = 1
            return p.result()
        self.assertEqual(round_of(changes, [done("a", {})])["payload"], {})

    def test_refused(self):
        with self.assertRaisesRegex(RuntimeError, "workflow=True"):
            step.call("a")
        for bad in (lambda: step.call(5), lambda: step.call("a", {"x": object()}), lambda: step.call("a", retries=-1),
                    lambda: step.wait_for("a b"), lambda: step.sleep("soon"), lambda: step.sleep(-1)):
            with self.assertRaises((TypeError, ValueError)):
                round_of(bad, [])

        def raw(request: Request): ...
        def yields(): yield 1
        def fn(): ...
        for target, options in ((raw, {}), (yields, {}), (fn, {"auth": fn}), (fn, {"cache": "5m"}), (fn, {"middlewares": [fn]})):
            with self.assertRaises(TypeError):
                cactuize(workflow=True, **options)(target)

    def test_names(self):
        def Fn(): ...
        def names():
            step.start("Shop.charge"); step.start(Fn, name="mine"); step.start(Fn)
        self.assertEqual([(s["name"], s["target"]) for s in round_of(names, [])["steps"]], [("Shop_charge", "Shop.charge"), ("mine", "Fn"), ("Fn", "Fn")])


if __name__ == "__main__":
    unittest.main()
