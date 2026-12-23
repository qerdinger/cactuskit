# CactusKIT

Lightweight Python SDK for declaring small API handlers and producing consistent responses.

See package metadata in `pyproject.toml`.

## Part of Cactus

CactusKIT is the Python SDK of the [Cactus platform](https://github.com/cactus-platform/cactus),
which turns `@cactuize` functions into container images and runs them on Kubernetes.

## Quick links

- Source: https://github.com/qerdinger/cactuskit
- Requires: Python 3.10+

## Overview

CactusKIT provides a single-purpose decorator `cactuize` to declare API entrypoints and a
small response wrapper `CactusResponse` so handlers return consistent, serializable objects.

Key pieces:

- `cactuize(...)` : decorator that validates/binds args, optionally enforces `auth`, and
  normalizes return values into `CactusResponse`.
- `CactusResponse` / `make_res()` : response object and factory with helpers (size, hash, timestamp).
- `CactusEncoder` : JSON encoder that can serialize `CactusResponse` instances.
- Enums: `HttpStatus`, `ApiProtocol`, `ApiMethod`.

## Installation

Install from source or PyPI when available:

```bash
pip install cactuskit
```

## Usage

Import the symbols from the module and declare handlers with `cactuize`.

```python
from cactuskit import ApiMethod, ApiProtocol, HttpStatus, cactuize

def authenticate():
    return True

@cactuize()
def simple_entrypoint():
    return f"Hello World from {simple_entrypoint}"

@cactuize(
    auth=authenticate,
    protocol=ApiProtocol.HTTP,
    method=ApiMethod.GET)
def entrypoint(name):
    return (HttpStatus.HTTP_CUSTOM(201), {
        "content": f"Hello {name}"
    })
```

Notes:
- Handler functions may return a plain payload (`dict` or `str`) or a tuple `(HttpStatus, payload)`.
- `auth` is a check returning a truthy value when the call is allowed. It may take the request.
  A refused call gets a 401 and the function does not run.
- `async def` functions work too, including async `auth` checks and middlewares.

## Middlewares

A middleware runs around the function, in the same instance. It takes the request and `next`, and
returns `next(request)`, or its own `Response` to answer early.

```python
def require_key(request, next):
    if request.headers.get("x-api-key") != os.environ["API_KEY"]:
        return Response({"error": "unauthorized"}, status=401)
    return next(request)

@cactuize(middlewares=[require_key])
def orders(id: str):
    return {"id": id}
```

A list runs in order. `parallel(...)` runs independent checks at the same time: they take only the
request, a returned `Response` refuses the call, and any other value is kept in `request.state`
under the middleware's name. Functions that do not take the request read it with `context()`.

```python
@cactuize(middlewares=[parallel(check_ip, load_user), require_key])
def me():
    return context().state["load_user"]
```

- The function runs only if every check passes; an exception in one is a 500.
- If several parallel checks refuse, the first one in the list answers.
- A sync middleware that takes `next` cannot come before anything async.
- Middlewares run on the platform. Calling the function directly, in a unit test, skips them.

## HTTP requests and responses

A function with a parameter annotated `Request` receives the request itself. Unless you say
otherwise it serves every method and every path below its name (`/web`, `/web/items/7`).

```python
from cactuskit import ApiMethod, Request, Response, cactuize, http

@cactuize()
def web(request: Request):
    if request.method == "PUT":
        return Response({"received": len(request.body)}, status=201)
    return Response(f"{request.method} {request.path} {request.query}")

@cactuize(entries=[http("GET", "/{name...}")])
def files(request: Request):
    return Response(request.path_params["name"])
```

`Request` has `method`, `path`, `query`, `query_string`, `headers` (lower-case names), `body`,
`path_params`, `text()` and `json()`. `Response(body, status, headers)` sends `str` as text,
`dict` and `list` as JSON and `bytes` as is. Bodies are not streamed, and the platform does not
forward `Set-Cookie`. Needs a Cactus platform with HTTP entry support.

## API Reference (short)

- `cactuize(protocol=ApiProtocol, method=ApiMethod, auth=None, middlewares=None, args_mtable=None, ...)`
  : declare a function as a Cactus entrypoint. Performs argument binding and converts results into
  `CactusResponse` objects. When `auth` is provided, a failed check returns a 401.
- `CactusResponse(payload, status_code)` : wrapper with helpers: `get_payload()`, `get_status_code()`,
  `get_timestamp()`, `get_payload_size()`, `get_payload_hash()`.
- `make_res(payload, status_code=HttpStatus.HTTP_OK)` : helper factory.
- `CactusEncoder` : `json.JSONEncoder` subclass that serializes `CactusResponse` instances.

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e . pytest
pytest
```

Tests are in `tests/`.

## Contributing

Contributions welcome. Open issues or pull requests and include tests for new behavior.

## License

[MIT](LICENSE)