"""``cactuize`` and ``cactuize_controller``: declare what the platform runs."""

import inspect
import warnings
from enum import Enum
from functools import wraps

from .entries import Binding, http, websocket
from .middleware import check_auth_signature, declared, flatten, require_shim
from .result import HttpStatus, make_res, to_response, unauthorized
from .settings import Network, Optimize, Resources
from .web import context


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


def run_auth(auth):
    """Runs an auth check, handing it the request when it takes one."""
    return auth(context()) if takes_argument(auth) else auth()


def takes_argument(fn) -> bool:
    return any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
               for p in inspect.signature(fn).parameters.values())


def _ref(x) -> str:
    """Reference to another function: a callable or its name."""
    return x if isinstance(x, str) else getattr(x, "__qualname__", str(x))


# Accepted, recorded, and not acted on by the platform yet.
_RESERVED = ("exits", "on_error", "pre", "post", "then", "isolation", "optimize", "debug", "env",
             "secrets")


def _warn_reserved(entries=None, network=None, **options):
    unused = [k for k in _RESERVED if options.get(k)]
    unused += [f"{b.kind} entries" for b in entries or [] if b.kind not in ("http", "websocket")]
    if _network(network) is not None and _network(network)["mode"] == "scoped":
        unused.append("network scoped")
    if unused:
        # FutureWarning, unlike DeprecationWarning, is shown by default.
        warnings.warn(f"cactuize: {', '.join(unused)}: not available on the platform yet, ignored",
                      FutureWarning, stacklevel=3)


def _listed(x):
    return [x] if isinstance(x, str) else list(x) if x is not None else None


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
    visibility=None,
    scopes=None,
    attributes=None,
    cache=None,
    vary=None,
    stateful=False,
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

    ``visibility`` says who may call the function: "public" (the default), "project",
    "private", a pattern of functions such as "shop/prod/*", or a list. ``scopes``
    are what it may do on Cactus, such as "cactus.v1.project.list@*".
    ``attributes`` are marks for other projects, which Cactus does not interpret.

    A function that yields sends an event stream: every value is one event.

    ``cache`` is how long a reply to a GET is given again, such as "5m". It is the
    same for every caller: the function only gets the headers named in ``vary``.

    ``protocol=ApiProtocol.WS`` makes a WebSocket of the function, and ``stateful``
    gives every connection an instance of its own; see ``cactuskit.sockets``.
    """
    if labels is not None:
        raise TypeError("labels= never did anything; use attributes={...}")
    _warn_reserved(entries=entries, exits=exits, on_error=on_error, pre=pre, post=post, then=then,
                   isolation=isolation, network=network, optimize=optimize, debug=debug, env=env,
                   secrets=secrets)

    socket = protocol is ApiProtocol.WS or any(b.kind == "websocket" for b in entries or [])
    if stateful and not socket:
        raise TypeError("stateful= is for WebSockets: add protocol=ApiProtocol.WS")
    if socket:
        if any(b.kind != "websocket" for b in entries or []):
            raise TypeError("a WebSocket function has no other entries")
        if middlewares:
            raise TypeError("middlewares run around requests; a WebSocket function has none")
        require_shim("websocket")

    def decorator(func):
        sig = inspect.signature(func)
        if socket and (len(sig.parameters) != (2 if "self" in sig.parameters else 1) or _takes_request(sig)):
            raise TypeError("a WebSocket function takes one argument: a "
                            + ("Socket" if stateful else "SocketEvent"))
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
                return None, make_res({"error": str(e)}, HttpStatus.HTTP_CUSTOM(400))
            bound.apply_defaults()
            return bound, None

        if middleware is not None:
            raise TypeError("middleware= never ran; use middlewares=[...]")
        # What an async generator yields is only read once the checks have passed.
        is_async = inspect.iscoroutinefunction(func) or inspect.isasyncgenfunction(func)
        check_auth_signature(auth, is_async)

        # ``call`` is the function without its auth check. The platform shim runs
        # auth and the middlewares itself, then ``call``. Anyone else goes through
        # ``wrapper``, which enforces auth, so the check cannot be skipped.
        if is_async:
            async def call(*args, **kwargs):
                bound, refused = bind(args, kwargs)
                if refused is not None:
                    return refused
                result = func(*bound.args, **bound.kwargs)
                return to_response(await result if inspect.isawaitable(result) else result)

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
                return to_response(func(*bound.args, **bound.kwargs))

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
        if socket:  # its one argument is no input, and what it returns no HTTP response
            call = func
        wrapper._cactus_runtime = {"auth": auth, "middlewares": chain, "call": call}
        if socket:
            wrapper._cactus_runtime["socket"] = "stateful" if stateful else "calls"
        wrapper._is_declared = True

        if entries:
            entry_list = list(entries)
        elif socket:
            entry_list = [websocket("/")]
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
                "visibility": _listed(visibility),
                "scopes": _listed(scopes),
                "attributes": dict(attributes) if attributes else None,
                "cache": cache,
                "vary": _listed(vary),
                "stateful": bool(stateful),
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
    _warn_reserved(pre=pre, isolation=isolation, network=network, optimize=optimize)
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
