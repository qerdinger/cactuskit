"""
The Cactus Library

Licensed under MIT - qerdinger @ 2026
Hosted on GitHub : https://github.com/qerdinger/cactuskit

As a matter of fact, the "cactuize" decorator name comes from an inspiration of @khalidbelk (https://github.com/khalidbelk)
"""

from enum import Enum, IntEnum
from functools import wraps
import inspect
import time as tm
import sys
import json
from typing import Union, Dict

from .spec import Binding, Network, Optimize, Resources, http
from .middleware import check_auth_signature, declared, flatten, require_shim
from .web import Request, Response, context

# Constants
DELIMITER = ";"
SIZE_TYPE = int
PAYLOAD_TYPE = Union[Dict, str]

# HTTP Status
class HttpStatus(IntEnum):
    HTTP_OK = 200
    HTTP_NOT_FOUND = 404

    @classmethod
    def HTTP_CUSTOM(cls, code: int) -> "HttpStatus":
        return cls(code)

    @classmethod
    def _missing_(cls, value: int) -> "HttpStatus":
        obj = int.__new__(cls, value)
        obj._name_ = f"HTTP_CUSTOM_{value}"
        obj._value_ = value
        return obj

# API Protocol & Method
class ApiProtocol(Enum):
    HTTP = 0
    WS = 1

class ApiMethod(Enum):
    GET = 0
    POST = 1
    PUT = 2
    PATCH = 3
    DELETE = 4
    HEAD = 5
    OPTIONS = 6
    ANY = 7

# Response Object
class CactusResponse:
    def __init__(self, payload: PAYLOAD_TYPE, status_code: HttpStatus):
        self._payload = payload
        self._status_code = status_code
        self._timestamp = tm.time()

    def __repr__(self) -> str:
        return DELIMITER.join([
            f"Status={self.get_status_code()}",
            f"PSize={self.get_payload_size()}b",
            f"PHash={self.get_payload_hash()}",
            f"Size={self.get_size()}b",
            f"Time={self.get_timestamp():.3f}"
        ])

    def get_payload(self) -> PAYLOAD_TYPE:
        return self._payload

    def get_payload_size(self) -> SIZE_TYPE:
        return sys.getsizeof(self._payload)

    def get_size(self) -> SIZE_TYPE:
        return sys.getsizeof(self)

    def get_payload_hash(self) -> int:
        if isinstance(self._payload, dict):
            return hash(frozenset(self._payload.items()))
        return hash(self._payload)

    def get_status_code(self) -> HttpStatus:
        return self._status_code

    def get_timestamp(self) -> float:
        return self._timestamp
    
class CactusEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, CactusResponse):
            return o.__dict__
        return super().default(o)


# Helpers
UNAUTHORIZED = {"error": "authentication required"}


def run_auth(auth):
    """Runs an auth check, handing it the request when it takes one."""
    return auth(context()) if takes_argument(auth) else auth()


def takes_argument(fn) -> bool:
    return any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
               for p in inspect.signature(fn).parameters.values())


def make_res(payload: PAYLOAD_TYPE,
             status_code: HttpStatus = HttpStatus.HTTP_OK) -> CactusResponse:
    return CactusResponse(payload, status_code)

def unauthorized() -> CactusResponse:
    return make_res(dict(UNAUTHORIZED), HttpStatus.HTTP_CUSTOM(401))


def to_response(result):
    """What a function returned, as a response object."""
    if isinstance(result, Response):
        return result
    if isinstance(result, PAYLOAD_TYPE):
        return make_res(result)
    if (
        isinstance(result, tuple)
        and len(result) == 2
        and isinstance(result[0], HttpStatus)
        and isinstance(result[1], PAYLOAD_TYPE)
    ):
        return make_res(result[1], status_code=result[0])
    raise TypeError(f"Unsupported handler signature: {result!r}")


# Function decorator (known as cactuize)
def _ref(x) -> str:
    """Reference to another function: a callable or its name."""
    return x if isinstance(x, str) else getattr(x, "__qualname__", str(x))


def _refs(xs) -> list:
    return [_ref(x) for x in (xs or [])]


def _network(n):
    if n is None:
        return None
    if isinstance(n, Network):
        return {"mode": n.mode, "functions": list(n.functions), "hosts": list(n.hosts)}
    return {"mode": Network(n).mode, "functions": [], "hosts": []}


def _takes_request(sig) -> bool:
    def label(a):
        return a if isinstance(a, str) else getattr(a, "__name__", "")
    return any(label(p.annotation).split(".")[-1] == "Request" for p in sig.parameters.values())


def cactuize(
    protocol=ApiProtocol.HTTP,
    method=None,
    auth=None,
    middleware=None,
    args_mtable=None,
    *,
    entries=None,
    exits=None,
    on_error=None,
    pre=None,
    post=None,
    middlewares=None,
    then=None,
    resources: Resources = None,
    concurrency=None,
    warm=None,
    isolation=None,
    network=None,
    optimize: Optimize = None,
    debug=None,
    env=None,
    secrets=None,
    labels=None,
    id=None,
    renamed_from=None):
    """
    Declares a function as a Cactus entrypoint.
    Metadata is attached to the exported callable (wrapper).

    ``protocol``/``method`` remain as sugar for a single HTTP entry; pass
    ``entries=[...]`` (see ``cactuskit.spec``) to declare several entry points.

    ``auth`` is a check returning a truthy value when the call is allowed; it may
    take the request. A refused call gets a 401 and the function does not run.
    ``middlewares`` wrap the function, see ``cactuskit.middleware``. They run on
    the platform; calling the function directly, as a unit test does, skips them.
    """
    def decorator(func):
        sig = inspect.signature(func)
        raw = _takes_request(sig)
        verb = method or (ApiMethod.ANY if raw else ApiMethod.GET)
        has_var_keyword = any(
            param.kind == inspect.Parameter.VAR_KEYWORD
            for param in sig.parameters.values()
        )

        def bind(args, kwargs):
            """The bound arguments, or the response for arguments that do not fit."""
            # Unknown fields of the input are dropped, unless the function takes
            # **kwargs or an explicit args_mtable asks for all of them.
            if args_mtable is None and not has_var_keyword:
                kwargs = {k: v for k, v in kwargs.items() if k in sig.parameters}
            try:
                bound = sig.bind(*args, **kwargs)
            except TypeError as e:
                return None, make_res({"error": str(e)}, HttpStatus.HTTP_CUSTOM(500))
            bound.apply_defaults()
            return bound, None

        if middleware is not None:
            raise TypeError("middleware= never ran; use middlewares=[...]")
        is_async = inspect.iscoroutinefunction(func)
        check_auth_signature(auth, is_async)

        # ``call`` is the function without its auth check. The platform shim runs
        # auth and the middlewares itself, then ``call``. Anyone else goes through
        # ``wrapper``, which enforces auth, so the check cannot be skipped.
        if is_async:
            async def call(*args, **kwargs):
                bound, refused = bind(args, kwargs)
                if refused is not None:
                    return refused
                return to_response(await func(*bound.args, **bound.kwargs))

            @wraps(func)
            async def wrapper(*args, **kwargs):
                if auth is not None:
                    allowed = run_auth(auth)
                    if inspect.isawaitable(allowed):
                        allowed = await allowed
                    if not allowed:
                        return unauthorized()
                return await call(*args, **kwargs)
        else:
            def call(*args, **kwargs):
                bound, refused = bind(args, kwargs)
                if refused is not None:
                    return refused
                try:
                    result = func(*bound.args, **bound.kwargs)
                except TypeError as e:
                    return make_res({"error": str(e)}, HttpStatus.HTTP_CUSTOM(500))
                return to_response(result)

            @wraps(func)
            def wrapper(*args, **kwargs):
                if auth is not None:
                    allowed = run_auth(auth)
                    if inspect.isawaitable(allowed):  # truthy, so it must never decide
                        raise TypeError("an async auth check needs an async function")
                    if not allowed:
                        return unauthorized()
                return call(*args, **kwargs)

        chain = declared(middlewares)
        if chain:
            require_shim("middlewares")
        wrapper._cactus_runtime = {"auth": auth, "middlewares": chain, "call": call}
        wrapper._is_declared = True

        if entries:
            entry_list = list(entries)
        else:
            entry_list = [http(verb.name, "/{path...}" if raw else "/")]
        if raw:
            entry_list = [
                Binding(b.kind, {**b.params, "request": "raw"}) if b.kind == "http" else b
                for b in entry_list
            ]
        wrapper._cactus = {
            "protocol": protocol,
            "method": verb,
            "auth": auth is not None,
            "middleware": middleware is not None,
            "spec": {
                "entries": [b.to_dict() for b in entry_list],
                "exits": [b.to_dict() for b in (exits or [])],
                "on_error": [b.to_dict() for b in (on_error or [])],
                "pre": _refs(pre),
                "post": _refs(post),
                "middlewares": _refs(flatten(middlewares)),
                "then": _refs(then),
                "resources": resources.to_dict() if resources else None,
                "concurrency": concurrency,
                "warm": warm,
                "isolation": isolation,
                "network": _network(network),
                "optimize": optimize.to_dict() if optimize else None,
                "debug": debug,
                "env": dict(env) if env else None,
                "secrets": list(secrets) if secrets else None,
                "labels": dict(labels) if labels else None,
                "id": id,
                "renamed_from": renamed_from,
            },
        }

        return wrapper

    return decorator


def cactuize_controller(
    prefix=None,
    *,
    middlewares=None,
    pre=None,
    resources: Resources = None,
    isolation=None,
    network=None,
    optimize: Optimize = None):
    """
    Declares a class as a controller: the class name is the controller and each
    ``@cactuize`` method is a function of the tree. Values set here are defaults
    inherited by every method (a method's own value wins).
    """
    chain = declared(middlewares)
    if chain:
        require_shim("middlewares")

    def decorator(cls):
        cls._cactus_middlewares = chain
        cls._cactus_controller = {
            "name": cls.__name__,
            "prefix": prefix if prefix is not None else cls.__name__.lower(),
            "middlewares": _refs(flatten(middlewares)),
            "pre": _refs(pre),
            "resources": resources.to_dict() if resources else None,
            "isolation": isolation,
            "network": _network(network),
            "optimize": optimize.to_dict() if optimize else None,
        }
        return cls

    return decorator
