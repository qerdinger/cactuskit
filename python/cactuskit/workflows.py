"""
Workflows: several calls whose progress is saved.

    order = chain("validate", "charge", parallel("send_email", "update_stock"), triggers=[queue("orders")])

Every function gets the result of the one before. After ``parallel`` the next one gets an object
with the result of each, by name. The platform goes through the steps, and nothing of the chain
runs in between: this module only records it.
"""

import re

from .declare import _destinations, _listed, _ref
from .entries import Binding
from .middleware import Parallel

__all__ = ["Chain", "chain"]


class Chain:
    """What ``chain`` returns. It is deployed under the name of the variable that it is assigned to."""

    def __init__(self, spec):
        self._cactus = {"spec": spec}

    def __call__(self, *args, **kwargs):
        raise TypeError("a chain runs on the platform: start it with one of its triggers, or with cactus.call")


def chain(*steps, triggers=None, visibility=None, description=None, on_success=None, on_error=None, id=None,
          renamed_from=None) -> Chain:
    """
    A workflow of functions, one after the other. Give them as themselves or by their names, and
    ``parallel(...)`` for those that run at the same time. Assign it to a name at the top level of a file.

    ``triggers`` start it, such as ``http("POST", "/")``, ``queue("orders")`` or ``cron("@daily")``. A
    request gets the id of its Run right away: ``{"run": "..."}``. ``on_success`` and ``on_error`` are
    queues or functions that get the result of the whole.
    """
    if not steps:
        raise TypeError("chain() needs at least one function")
    for t in triggers or ():
        if not isinstance(t, Binding) or t.kind not in ("http", "cron", "queue", "webhook"):
            raise TypeError(f"a chain starts with http, cron, queue or webhook triggers, not {t!r}")
    return Chain({
        "entries": [t.to_dict() for t in triggers or ()],
        "visibility": _listed(visibility),
        "description": description,
        "on_success": _destinations("on_success", on_success),
        "on_error": _destinations("on_error", on_error),
        "id": id,
        "renamed_from": renamed_from,
        "workflow": _workflow(steps),
    })


def _workflow(members) -> dict:
    steps, taken, before, given = [], set(), [], None
    for m in members:
        group = []
        for f in m.members if isinstance(m, Parallel) else (m,):
            if not isinstance(f, str) and not callable(f) or isinstance(f, Chain):
                raise TypeError(f"the steps of a chain are functions, their names, or parallel(...), got {f!r}")
            function = _ref(f).split("<locals>.")[-1]
            base = name = re.sub(r"[^A-Za-z0-9_]", "_", function)
            n = 2
            while name in taken:
                name, n = f"{base}_{n}", n + 1
            taken.add(name)
            group.append(name)
            steps.append({"name": name, "call": function, **({"after": before, "input": given} if before else {})})
        before = group
        given = {g: "${steps.%s}" % g for g in group} if isinstance(m, Parallel) else "${steps.%s}" % group[0]
    return {"steps": steps, "output": given}
