"""
Middlewares run around a function, inside its own instance.

A list is a chain, run in order. Each one takes the request and ``next``, and
returns a response: that of ``next(request)``, or its own to answer early.

    def timed(request, next):
        response = next(request)
        print("took", ...)
        return response

``parallel(...)`` groups independent checks that run at the same time. They take
only the request. Returning a ``Response`` refuses the call; any other value is
kept in ``request.state`` under the middleware's name.

    @cactuize(middlewares=[parallel(check_ip, load_user), timed])
    def orders(request: Request): ...

The platform runs them; this module only records what was declared.
"""

import inspect
import os
from dataclasses import dataclass
from typing import Callable, Tuple, Union

Ref = Union[Callable, str]


@dataclass(frozen=True)
class Parallel:
    """A group of middlewares that run at the same time."""
    members: Tuple[Ref, ...]


def parallel(*members: Ref) -> Parallel:
    if not members:
        raise ValueError("parallel() needs at least one middleware")
    for m in members:
        _check(m, "parallel() takes middlewares")
    names = [name_of(m) for m in members]
    repeated = {n for n in names if names.count(n) > 1}
    if repeated:
        raise ValueError(f"parallel() has several middlewares named {sorted(repeated)}")
    return Parallel(tuple(members))


def name_of(ref: Ref) -> str:
    return ref if isinstance(ref, str) else getattr(ref, "__name__", str(ref))


def declared(middlewares) -> tuple:
    """The validated chain: callables, names and Parallel groups."""
    chain = tuple(middlewares or ())
    for m in chain:
        if not isinstance(m, Parallel):
            _check(m, "middlewares are functions, their names or parallel(...)")
    return chain


def flatten(middlewares) -> list:
    """Every middleware in declaration order, without the grouping."""
    out = []
    for m in middlewares or ():
        out.extend(m.members if isinstance(m, Parallel) else [m])
    return out


def _check(ref, message):
    if not isinstance(ref, str) and not callable(ref):
        raise TypeError(f"{message}, got {ref!r}")


def check_auth_signature(auth, is_async: bool):
    if auth is not None and inspect.iscoroutinefunction(auth) and not is_async:
        raise TypeError("an async auth check needs an async function")


def require_shim(feature: str):
    """
    Refuses to load on a platform that would silently skip ``feature``. The shim
    sets CACTUS_TARGET, and since cactuskit 0.4 lists what it supports.
    """
    if "CACTUS_TARGET" in os.environ and feature not in os.environ.get("CACTUS_SHIM_FEATURES", "").split(","):
        raise RuntimeError(f"this Cactus platform does not run {feature}; upgrade it")
