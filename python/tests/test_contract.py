"""The declarations of contract/cases, as Python writes them."""
import json
import pathlib
import unittest

from cactuskit import (ApiMethod, ApiProtocol, Chain, Request, Resources, cactuize, chain, cron, function, http, parallel,
                       queue, webhook, websocket)

CASES = pathlib.Path(__file__).parents[2] / "contract" / "cases"
SAME = ("warm", "network", "id", "renamed_from", "visibility", "scopes", "attributes", "cache", "vary", "stateful",
        "workflow",
        "retries")
BUILDERS = {"cron": cron, "queue": queue, "webhook": webhook, "function": function}
LIMITS = ("cpu", "memory", "timeout", "max_concurrency")


def middleware(name):
    def fn(request, next=None):
        ...
    fn.__name__ = fn.__qualname__ = name
    return fn


def trigger(t):
    if isinstance(t, list):
        return http(*t)
    (kind, args), = t.items()
    return BUILDERS[kind](*(args if isinstance(args, list) else [args]))


def declare(options, raw, of_a_class=False):
    kwargs = {k: options[k] for k in SAME if k in options}
    limits = {k: options[k] for k in LIMITS if k in options}
    if limits:
        kwargs["resources"] = Resources(**limits)
    for option in ("on_success", "on_error"):
        if option in options:
            kwargs[option] = [trigger(d) for d in options[option]]
    if "websocket" in options:
        kwargs["protocol"] = ApiProtocol.WS
        if "path" in options:
            kwargs["triggers"] = [websocket(options["path"])]
    elif "triggers" in options:
        kwargs["triggers"] = [trigger(t) for t in options["triggers"]]
    elif "path" in options:
        kwargs["triggers"] = [http(options["method"], options["path"])]
    elif "method" in options:
        kwargs["method"] = ApiMethod[options["method"]]
    if "middlewares" in options:
        kwargs["middlewares"] = [parallel(*map(middleware, m)) if isinstance(m, list) else middleware(m)
                                 for m in options["middlewares"]]

    if of_a_class:
        return cactuize(prefix=options.get("prefix"), **kwargs)(type("Admin", (), {}))
    if "websocket" in options:
        @cactuize(**kwargs)
        def fn(event):
            ...
    elif raw:
        @cactuize(**kwargs)
        def fn(request: Request):
            ...
    else:
        @cactuize(**kwargs)
        def fn():
            ...
    return fn


def declare_chain(options):
    steps = [parallel(*s) if isinstance(s, list) else s for s in options["steps"]]
    given = {k: [trigger(t) for t in options[k]] for k in ("triggers", "on_success", "on_error") if k in options}
    return chain(*steps, **given, **{k: options[k] for k in ("visibility", "id", "renamed_from") if k in options})


def neutral(fn):
    if isinstance(fn, Chain):
        return {k: v for k, v in fn._cactus["spec"].items() if v}
    of_a_class = isinstance(fn, type)
    spec = dict(fn._cactus_controller if of_a_class else fn._cactus["spec"])
    spec["network"] = (spec["network"] or {}).get("mode")
    spec["middlewares"] = [n.split(".")[-1] for n in spec["middlewares"]]
    if of_a_class:
        del spec["name"], spec["auth"]
        return {k: v for k, v in spec.items() if v}
    spec["middleware_groups"] = [[f.__name__ for f in m.members]
                                 for m in fn._cactus_runtime["middlewares"] if hasattr(m, "members")]
    return {k: v for k, v in spec.items() if v}


class ContractTest(unittest.TestCase):
    def test_cases(self):
        cases = sorted(CASES.glob("*.json"))
        self.assertTrue(cases)
        for path in cases:
            with self.subTest(path.stem):
                case = json.loads(path.read_text())
                options = case["options"]
                declared = (declare_chain(options) if case.get("chain")
                            else declare(options, case.get("raw", False), case.get("class", False)))
                self.assertEqual(neutral(declared), case["neutral"])


if __name__ == "__main__":
    unittest.main()
