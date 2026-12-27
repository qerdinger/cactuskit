"""``cactuize``: declares what the platform runs."""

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
_RESERVED = ("isolation", "optimize", "debug", "env", "secrets")
# Recorded once, and never acted on.
_REMOVED = ("exits", "then", "pre", "post")
# What a class can say for its methods. The others are about one function.
_OF_A_CLASS = ("prefix", "auth", "middlewares", "resources", "warm", "isolation", "network", "optimize", "visibility",
               "scopes", "attributes", "retries", "on_success", "on_error")
_WORKING = ("http", "websocket", "cron", "queue", "webhook")


def _refuse_removed(options):
    for name in options:
        if name in _REMOVED:
            raise TypeError(f"{name}= never had an effect, and was removed")
        raise TypeError(f"cactuize() got an unexpected keyword argument {name!r}")


def _warn_reserved(triggers=None, network=None, **options):
    unused = [k for k in _RESERVED if options.get(k)]
    unused += [f"{b.kind} triggers" for b in triggers or [] if b.kind not in _WORKING]
    if _network(network) is not None and _network(network)["mode"] == "scoped":
        unused.append("network scoped")
    if unused:
        # FutureWarning, unlike DeprecationWarning, is shown by default.
        warnings.warn(f"cactuize: {', '.join(unused)}: not available on the platform yet, ignored",
                      FutureWarning, stacklevel=3)


def _destinations(option, given):
    """The queues and functions of ``on_success`` or ``on_error``. A function may be given as itself, or by its name."""
    if given is None:
        return []
    out = []
    for d in [given] if isinstance(given, (str, Binding)) or callable(given) else given:
        d = d if isinstance(d, Binding) else Binding("function", {"name": _ref(d)})
        if d.kind not in ("queue", "function"):
            raise TypeError(f"{option}= takes queues and functions, not {d.kind}")
        out.append(d.to_dict())
    return out


def _check_retries(retries):
    if retries is not None and (not isinstance(retries, int) or isinstance(retries, bool) or retries < 0):
        raise TypeError("retries= is how often to try again: 0 or more")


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
    triggers=None,
    entries=None,
    prefix=None,
    retries=None,
    on_success=None,
    on_error=None,
    middlewares=None,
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
    workflow=False,
    id=None,
    renamed_from=None,
    **removed):
    """
    Declares a function, or a class of functions.

    ``triggers`` say what starts the function, such as ``http("GET", "/{id}")``. ``method`` is
    short for a single HTTP trigger on the path "/". ``entries`` is the former name of ``triggers``.

    On a class, the options are what its decorated methods inherit: ``visibility``, ``scopes``,
    ``auth``, ``resources``, ``network``, ``warm``, ``retries``, ``on_success`` and ``on_error`` are
    defaults, and a value of the method wins.
    ``middlewares`` of the class run first, and ``attributes`` are merged. ``prefix`` is where its
    functions are served, by default the name of the class. Only decorated methods are deployed.

    ``auth`` is a check returning a truthy value when the call is allowed; it may
    take the request. A refused call gets a 401 and the function does not run.
    ``middlewares`` wrap the function, see ``cactuskit.middleware``. They run on
    the platform; calling the function directly, as a unit test does, skips them.

    ``visibility`` says who may call the function: "public" (the default), "project",
    "private", a pattern of functions such as "shop/prod/*", or a list. ``scopes``
    are what it may do on Cactus, such as "cactus.v1.project.list@*".
    ``attributes`` are marks for other projects, which Cactus does not interpret.

    ``cron("0 3 * * *")`` and ``queue("mail")`` start the function without anyone waiting: that
    is a Run. ``retries`` is how often it is tried again after an error, by default 3 for a queue
    and 0 for a schedule. ``on_success`` and ``on_error`` are queues or functions that get the
    result. A Run may happen twice after a crash: ``current_run().id`` stays the same. Neither
    ``auth`` nor middlewares run for it, and the function is "private" unless it says otherwise.

    ``workflow=True`` saves the progress of the function at every step, see ``cactuskit.step``. A
    request that starts it gets the id of its Run right away, and "POST" is its default method.
    After an error it is tried again 3 times by default, and goes on after the last step.

    A function that yields sends an event stream: every value is one event.

    ``cache`` is how long a reply to a GET is given again, such as "5m". It is the
    same for every caller: the function only gets the headers named in ``vary``.

    ``protocol=ApiProtocol.WS`` makes a WebSocket of the function, and ``stateful``
    gives every connection an instance of its own; see ``cactuskit.sockets``.
    """
    given = {k: v for k, v in locals().items() if k != "removed" and v is not None}
    if inspect.isclass(protocol) or inspect.isfunction(protocol):  # @cactuize without parentheses
        return cactuize()(protocol)
    _refuse_removed(removed)
    if labels is not None:
        raise TypeError("labels= never did anything; use attributes={...}")
    if triggers is not None and entries is not None:
        raise TypeError("entries= is the former name of triggers=: use only triggers=[...]")
    if entries is not None:
        triggers = entries
    if triggers is not None and not triggers:
        raise TypeError("triggers= is empty: nothing would start the function")
    _warn_reserved(triggers=triggers, isolation=isolation, network=network,
                   optimize=optimize, debug=debug, env=env, secrets=secrets)

    _check_retries(retries)
    succeeded, failed = _destinations("on_success", on_success), _destinations("on_error", on_error)
    queued = [b.kind for b in triggers or [] if b.kind in ("cron", "queue", "webhook")]
    if queued:
        if middlewares:
            raise TypeError(f"middlewares run around requests, and would not run for a {queued[0]} trigger")
        require_shim("runs")

    socket = protocol is ApiProtocol.WS or any(b.kind == "websocket" for b in triggers or [])
    if stateful and not socket:
        raise TypeError("stateful= is for WebSockets: add protocol=ApiProtocol.WS")
    if socket:
        if any(b.kind != "websocket" for b in triggers or []):
            raise TypeError("a WebSocket function has no other triggers")
        if middlewares:
            raise TypeError("middlewares run around requests; a WebSocket function has none")
        require_shim("websocket")

    if workflow:
        for option, value in (("auth", auth), ("middlewares", middlewares), ("cache", cache)):
            if value:
                raise TypeError(f"{option}= is about requests that wait for an answer, and nobody waits for a workflow")
        if socket:
            raise TypeError("a workflow takes an input, not a WebSocket")
        require_shim("workflow")

    def decorator(func):
        if inspect.isclass(func):
            return _declare_class(func, given)
        if prefix is not None:
            raise TypeError("prefix= is for classes; the path of a function is in its triggers")
        sig = inspect.signature(func)
        if socket and (len(sig.parameters) != (2 if "self" in sig.parameters else 1) or _takes_request(sig)):
            raise TypeError("a WebSocket function takes one argument: a "
                            + ("Socket" if stateful else "SocketEvent"))
        raw = _takes_request(sig)
        if raw and queued:
            raise TypeError(f"a {queued[0]} trigger has no Request to give")
        if workflow and (raw or inspect.isgeneratorfunction(func) or inspect.isasyncgenfunction(func)):
            raise TypeError("a workflow takes an input and returns a result: no Request, and no yield")
        verb = method or (ApiMethod.ANY if raw else ApiMethod.POST if workflow else ApiMethod.GET)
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

        def auth_of(args):
            """The check of the function, or else that of the class of its ``self``."""
            if auth is not None or "self" not in sig.parameters or not args:
                return auth
            return getattr(args[0], "_cactus_auth", None)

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
                check = auth_of(args)
                if check is not None:
                    allowed = run_auth(check)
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
                check = auth_of(args)
                if check is not None:
                    allowed = run_auth(check)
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

        if triggers:
            entry_list = list(triggers)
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
                "retries": retries,
                "on_success": succeeded,
                "on_error": failed,
                "middlewares": _refs(flatten(middlewares)),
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
                "workflow": {"code": True} if workflow else None,
                "id": id,
                "renamed_from": renamed_from,
            },
        }

        return wrapper

    return decorator


def _declare_class(cls, given):
    """What ``cactuize`` does to a class. given are the options that have a value."""
    unfit = sorted(k for k, v in given.items() if k not in _OF_A_CLASS and v is not False and v is not ApiProtocol.HTTP)
    if unfit:
        raise TypeError(f"{', '.join(unfit)}: for the methods of a class, not for the class")
    get = given.get
    _check_retries(get("retries"))
    chain = declared(get("middlewares"))
    if chain:
        require_shim("middlewares")
    auth = get("auth")
    if auth is not None:
        require_shim("class-auth")
        for method in vars(cls).values():
            runtime = getattr(method, "_cactus_runtime", None)
            if runtime is not None and runtime["auth"] is None:
                call = runtime["call"]
                check_auth_signature(auth, inspect.iscoroutinefunction(call) or inspect.isasyncgenfunction(call))
    cls._cactus_auth = staticmethod(auth) if auth is not None else None
    cls._cactus_middlewares = chain
    resources, optimize = get("resources"), get("optimize")
    cls._cactus_controller = {
        "name": cls.__name__,
        "prefix": get("prefix") or cls.__name__.lower(),
        "auth": auth is not None,
        "middlewares": _refs(flatten(get("middlewares"))),
        "resources": resources.to_dict() if resources else None,
        "warm": get("warm"),
        "isolation": get("isolation"),
        "network": _network(get("network")),
        "optimize": optimize.to_dict() if optimize else None,
        "visibility": _listed(get("visibility")),
        "scopes": _listed(get("scopes")),
        "attributes": dict(get("attributes")) if get("attributes") else None,
        "retries": get("retries"),
        "on_success": _destinations("on_success", get("on_success")),
        "on_error": _destinations("on_error", get("on_error")),
    }
    return cls


def cactuize_controller(prefix=None, **options):
    """The former name of ``cactuize`` for a class."""
    warnings.warn("cactuize_controller is now called cactuize: @cactuize(prefix=...)", DeprecationWarning, stacklevel=2)

    def decorator(cls):
        if not inspect.isclass(cls):
            raise TypeError("cactuize_controller is for classes")
        return cactuize(prefix=prefix, **options)(cls)

    return decorator
