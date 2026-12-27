"""
The steps of a workflow that is written as a function.

    from cactuskit import StepError, cactuize, http, step

    @cactuize(workflow=True, triggers=[http("POST", "/orders")])
    def order(order_id: str, amount: int):
        payment = step.call("charge", {"id": order_id}, retries=3)
        if amount > 1000:
            step.wait_for("approval", timeout="3d")
        try:
            step.call("ship", {"id": order_id})
        except StepError:
            step.call("refund", {"payment": payment["id"]})

The function stops at a step whose result is not there yet, and its instance is free. Later it runs
again **from the top**, and gets the results so far right away. So it must ask for the same steps every
time: put anything random, the time, and everything with an effect into functions that it calls.
"""

import json
import re
import threading
from datetime import timedelta
from typing import Any, Callable, Mapping, Optional, Union

from .declare import _check_retries, _ref

__all__ = ["Pending", "StepError", "call", "sleep", "start", "wait_for"]

Duration = Union[float, str, timedelta]
_UNITS = {"ms": 0.001, "s": 1, "m": 60, "h": 3600, "d": 86400}


class StepError(Exception):
    """A step finally failed. ``code`` says how, such as "handler_error" or "wait_timeout"."""

    def __init__(self, step: str, code: str, message: str):
        super().__init__(f"step {step}: {message or code}")
        self.step, self.code, self.message = step, code, message


class _Stop(BaseException):
    """Ends the function until a step is done. Not an Exception, so that ``except Exception`` lets it through."""


class Pending:
    """A step that has begun. ``result()`` returns its result, or raises a StepError."""

    def __init__(self, flow: "_Flow", name: str):
        self._flow, self.name = flow, name

    def result(self) -> Any:
        return self._flow.result(self.name)


def call(function: Union[str, Callable], input: Optional[Mapping[str, Any]] = None, *, retries: Optional[int] = None,
         name: Optional[str] = None) -> Any:
    """
    Calls a function of the project and returns its result. ``retries`` is how often to try again after an
    error, by default what the function says. A StepError says that it finally failed. ``name`` is that of
    the step, by default the function's, with a number when it comes again.
    """
    return start(function, input, retries=retries, name=name).result()


def start(function: Union[str, Callable], input: Optional[Mapping[str, Any]] = None, *, retries: Optional[int] = None,
          name: Optional[str] = None) -> Pending:
    """Like ``call``, without waiting: several can run at the same time. The workflow ends after all of them."""
    _check_retries(retries)
    if not isinstance(function, str) and not callable(function):
        raise TypeError(f"a step calls a function or its name, not {function!r}")
    target = _ref(function).split("<locals>.")[-1]
    # Through JSON now, so that a value without that form fails here and not on the platform.
    return _current().ask("call", target, name, input=json.loads(json.dumps(dict(input or {}))), retries=retries)


def wait_for(event: str, *, timeout: Optional[Duration] = None, name: Optional[str] = None) -> Any:
    """
    Waits for an event that someone sends to this Run, and returns its data. Without one after ``timeout``,
    in seconds or as "3d", it raises a StepError with the code "wait_timeout".
    """
    if not isinstance(event, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", event):
        raise ValueError("the name of an event has letters, digits, _, - and ., 64 at most")
    return _current().ask("wait", event, name, timeout=None if timeout is None else _seconds(timeout)).result()


def sleep(duration: Duration, *, name: Optional[str] = None) -> None:
    """Waits without an instance, for seconds or as long as "12h" says."""
    _current().ask("sleep", "", name, timeout=_seconds(duration)).result()


def _seconds(d: Duration) -> float:
    if isinstance(d, timedelta):
        s = d.total_seconds()
    elif isinstance(d, str):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(ms|s|m|h|d)", d)
        if not m:
            raise ValueError(f"{d!r} is not a duration such as 90s, 2h or 3d")
        s = float(m[1]) * _UNITS[m[2]]
    else:
        s = float(d)
    if not 0 < s < 10 * 366 * 86400:
        raise ValueError(f"{d!r} is not a duration: more than nothing, and at most ten years")
    return s


class _Flow:
    """One run of the function: what it got before, and what it asks for now."""

    def __init__(self, history):
        self.history = {s["name"]: s for s in history}
        self.asked, self.seen, self.new = [], set(), []
        self.stopped, self.broken = False, None
        self.lock = threading.Lock()

    def ask(self, kind, target, name, **new) -> Pending:
        with self.lock:
            if self.stopped:  # such as in a finally
                raise _Stop
            base = name = name or re.sub(r"[^A-Za-z0-9_]", "_", target) or kind
            n = 2
            while name in self.asked:
                name, n = f"{base}_{n}", n + 1
            self.asked.append(name)
            before = self.history.get(name)
            if before is None:
                self.new.append({"name": name, "kind": kind, "target": target, **{k: v for k, v in new.items() if v is not None}})
            elif (before["kind"], before.get("target") or "") != (kind, target):
                self.fail(f"step {name} was {before['kind']} {before.get('target') or ''}, and is {kind} {target} now")
            return Pending(self, name)

    def fail(self, message):
        self.stopped, self.broken = True, message.rstrip()
        raise _Stop

    def result(self, name):
        with self.lock:
            s = self.history.get(name)
            if self.stopped or s is None or s["state"] == "running":
                self.stopped = True
                raise _Stop
            self.seen.add(name)
        if s["state"] != "succeeded":
            e = s.get("error") or {}
            raise StepError(name, e.get("code") or s["state"], e.get("message") or "")
        return json.loads(json.dumps(s.get("result")))  # a copy: changing it must not change the next one


_flow: Optional[_Flow] = None


def _current() -> _Flow:
    if _flow is None:
        raise RuntimeError("steps are for a function with workflow=True, while the platform runs it")
    return _flow


def _replay(history, run) -> dict:
    """
    What the platform shim calls. ``run`` calls the function and returns the fields of the reply. The flag, and
    not the exception, says whether the function stopped: a bare ``except`` cannot hide it.
    """
    global _flow
    flow = _flow = _Flow(history)
    error = reply = None
    try:
        reply = run()
        for name in flow.asked:  # nobody looked at these: the end of the workflow does
            if name not in flow.seen:
                flow.result(name)
    except BaseException as e:
        error = e
    finally:
        _flow = None
    if flow.broken is None and (flow.stopped or error is None):
        missing = [n for n in flow.history if n not in flow.asked]
        if missing:
            flow.broken = f"it asked for step {missing[0]} before, and not this time"
    if flow.broken is not None:
        return _failed("replay_mismatch", f"the workflow took another way than before: {flow.broken}. "
                       "It must ask for the same steps every time it runs")
    if flow.stopped:
        return {"status": 200, "payload": None, "suspended": True, "steps": flow.new}
    if isinstance(error, StepError):
        return _failed(error.code, str(error))
    if error is not None:
        raise error
    return reply


def _failed(code, message) -> dict:
    return {"status": 500, "payload": None, "final": True, "error": {"code": code, "message": message}}
