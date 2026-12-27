# Python on Cactus

Same outline for every runtime: [Python](python.md) · [Node.js](node.md) · [Go](go.md)

## 1. Quick start

`app.py`:

```python
from cactuskit import cactuize

@cactuize()
def hello(name: str = "world"):
    return {"hello": name}
```

```sh
cactus deploy . --name my-project
cactus invoke prod "hello?name=ada"      # {"hello":"ada"}
```

`cactuskit` is added to the image for you. Install it locally for your editor and tests:
`pip install cactuskit`.

## 2. Declaring functions

A function is a top-level function with `@cactuize(...)`. It is served below its name: `/hello`.

```python
from cactuskit import ApiMethod, Resources, cactuize, http

@cactuize(method=ApiMethod.POST)
def create(order: dict):
    return {"created": order}

@cactuize(
    triggers=[http("GET", "/{id}"), http("DELETE", "/{id}")],
    resources=Resources(memory="256Mi", cpu="500m", timeout="5s", max_concurrency=10),
    warm=1,
    network="full",
)
def item(id: str):
    return {"id": id}
```

| Option | Meaning | Default |
|---|---|---|
| `method` | one HTTP method, served at `/` | `GET` |
| `triggers` | what starts it: one or more `http(method, path)`. Formerly `entries` | from `method` |
| `resources` | `Resources(cpu, memory, timeout, max_concurrency)` | platform limits, 30s |
| `warm` | instances kept alive per environment, 16 at most | `0` |
| `cache`, `vary` | how long a reply to `GET` is kept, such as `"5m"`, and the request headers it depends on | none |
| `protocol`, `stateful` | `ApiProtocol.WS` serves a [WebSocket](#websockets); `stateful=True` gives each connection an instance | HTTP |
| `network` | `"isolated"`, `"cactus"` to call other functions and Cactus, or `"full"` for the internet as well | `"isolated"` |
| `visibility` | who may call it: `"public"`, `"project"`, `"private"`, a pattern such as `"shop/prod/*"`, or a list | `"public"` |
| `scopes` | what it may do on Cactus, such as `"cactus.v1.project.list@*"` | none |
| `attributes` | marks for other projects, which Cactus does not interpret | none |
| `auth` | a check that allows the call or not | none |
| `middlewares` | what runs around the function | none |
| `id`, `renamed_from` | keep a function's history through a rename | |

Values are read without running your code, so write them out: `warm=2`, not `warm=COUNT`.

### Classes

A class groups functions under a prefix, and sets their defaults. `Orders.get` is served at
`/orders/{id}`, and only the functions of the same project may call it:

```python
@cactuize(prefix="orders", visibility="project", resources=Resources(memory="256Mi"))
class Orders:
    @cactuize(triggers=[http("GET", "/{id}")])
    def get(self, id: str):
        return {"id": id}

    @cactuize(visibility="private")
    def recount(self):
        return {}
```

| Option of the class | What a method gets |
|---|---|
| `prefix` | the path its functions are below; the name of the class by default |
| `visibility`, `scopes`, `auth`, `resources`, `network`, `warm` | a default: its own value wins |
| `middlewares` | they run first, then its own |
| `attributes` | merged with its own, whose keys win |

Every other option belongs on a method. Only decorated methods are deployed, and the class has to be
decorated too. The deploy warns about a method that more callers reach than the class says.

Each method is a function with instances of its own: methods share no memory, so `self.count = 1` in one is
not seen by another. `@cactuize_controller` is the former name of the decorator of a class.

## 3. Inputs

The fields of the JSON body are the function's arguments; without a body, those of the query string,
as text. A path parameter wins over a field of the same name. Fields the function does not declare
are dropped, unless it takes `**kwargs`. A missing required argument is a 400.

## 4. Outputs, status codes and errors

Any JSON value is a 200. Return a pair to choose the status:

```python
from cactuskit import HttpStatus

@cactuize()
def find(id: str):
    if id != "1":
        return HttpStatus.HTTP_NOT_FOUND, {"error": "no such item"}
    return HttpStatus.HTTP_CUSTOM(203), {"id": id}
```

An exception is a 500 with a generic message. The traceback goes to the logs.

## 5. Raw HTTP

A parameter annotated `Request` receives the request. The function then serves every method and path
below its name, unless you say otherwise. A `Response` chooses the status, headers and body.

```python
from cactuskit import Request, Response

@cactuize()
def web(request: Request):
    if request.method == "PUT":
        return Response({"received": len(request.body)}, status=201)
    return Response(f"<p>{request.path}</p>", headers={"Content-Type": "text/html"})
```

`str` is sent as text, `dict` and `list` as JSON, `bytes` as is. Bodies are not streamed, and
`Set-Cookie` is not forwarded.

### Auth and middlewares

`auth` returns a truthy value to allow the call. Otherwise the caller gets a 401 and nothing runs.

```python
import hmac
import os

def has_key(request):
    return hmac.compare_digest(request.headers.get("x-api-key", ""), os.environ["API_KEY"])

@cactuize(auth=has_key)
def private():
    return {"ok": True}
```

A middleware runs around the function. It returns `next(request)`, or its own `Response`:

```python
import time

def timed(request, next):
    start = time.perf_counter()
    response = next(request)
    print(f"{request.path} took {time.perf_counter() - start:.3f}s")
    return response
```

A list runs in order. `parallel(...)` runs independent checks at the same time, so they cost as much
as the slowest instead of their sum. They take only the request: a `Response` refuses the call, and
any other value is kept under the check's name.

```python
from cactuskit import context, parallel

def load_user(request):
    name = request.headers.get("x-user")
    return {"name": name} if name else Response({"error": "who are you?"}, status=401)

def check_quota(request):
    return 10

@cactuize(middlewares=[parallel(load_user, check_quota), timed])
def me():
    return context().state["load_user"]
```

- The function runs only if every check passes. An exception in one is a 500.
- If several refuse, the first in the list answers.
- `async def` works everywhere. A sync middleware taking `next` cannot come before async code.
- A unit test that calls the function directly skips the middlewares, but not `auth`.

## 6. Logs and debug

Everything printed or logged is a log line of its call: `cactus logs --function hello`. Outside
production, `cactus invoke --debug` shows the error and its traceback.

## 7. Dependencies and versions

Dependencies come from `requirements.txt`. `pyproject.toml` and `Pipfile` are not supported yet.
Python 3.12 is the default. See [versions](versions.md).

## 8. Environment variables and secrets

They are ordinary variables, read with `os.environ` and declared per environment in `cactus.yaml`:

```yaml
env:
  prod:
    GREETING: hello
    API_KEY: { secret: true }
```

`cactus env set API_KEY --env prod` stores the secret, read from standard input. A deploy fails while
one is missing. A changed secret reaches new instances within about a minute.

## 9. Cold starts, `warm` and concurrency

The first call starts an instance; it then stays for five minutes. Import modules and create clients
at the top of the file: that runs once per instance, not per call. `warm=N` keeps N instances ready.

An instance serves one call at a time, `async def` included, so ten calls at once need ten instances.
Async clients keep their connections between calls. Work left running after the reply is not
supported.

## 10. Testing locally

`cactuize` functions are still functions. They return a response object:

```python
assert hello(name="ada").get_payload() == {"hello": "ada"}
assert int(find(id="2").get_status_code()) == 404
```

Use `asyncio.run(...)` for async ones.

## 11. Limits and error codes

Not available yet: triggers other than HTTP and WebSockets, `on_error`, `isolation`,
`optimize`, `scoped(...)` networks, `debug`, `env`, `secrets`. Using one warns.

| Code | Problem | Fix |
|---|---|---|
| `PY001` | syntax error | fix the line given |
| `PY002` | `middlewares` is not a list of names and `parallel(...)` groups | name the functions; no lambdas or variables |
| `PY003` | a sync middleware runs before async code | make it `async def` and `await next(request)` |
| `PY004` | unknown option | check the table above |
| `PY005` | an option's value cannot be read | write it as a literal |
| `CFG130` | `middlewares` in `cactus.yaml` | declare them in code |

## Sending events and other streams

A function that yields sends an event stream (Server-Sent Events), which browsers read with
`EventSource`. Every value is one event: text as it is, anything else as JSON.

```python
import time
from cactuskit import Resources, Response, ServerEvent, cactuize

@cactuize(resources=Resources(timeout="15m"))
def progress(job: str):
    for percent in range(0, 101, 10):
        yield ServerEvent({"job": job, "percent": percent}, event="progress", id=str(percent))
        time.sleep(1)

@cactuize()
def export():
    rows = (f"{n},{n * n}\n" for n in range(1000))
    return Response(rows, headers={"content-type": "text/csv"})
```

`async def` works too. The status is sent before the first value, so check the input before you yield.

The function's `timeout` limits the whole stream, so set one that is long enough. An open stream holds an
instance, and a function has 20 of them at most per environment by default (`stream.max_open`). When
the client leaves, the instance is stopped. With `cache`, a reply is never sent in parts.

## WebSockets

With `protocol=ApiProtocol.WS`, connect, every message and disconnect are calls of the function. What it
returns is sent to the client: `str` and `bytes` as they are, other values as JSON, nothing for `None`.
`event.session` is a dict that lasts until the client leaves.

```python
from cactuskit import ApiProtocol, Response, SocketEvent, cactuize, cactus, websocket

@cactuize(protocol=ApiProtocol.WS, triggers=[websocket("/{room}")], network="cactus")
def chat(event: SocketEvent):
    if event.type == "connect":
        if "name" not in event.query:
            return Response("who are you?", status=400)  # refuses the client
        event.session["name"] = event.query["name"]
    elif event.type == "message":
        line = f"{event.session['name']}: {event.message}"
        for other in cactus.connections("chat"):
            if other["id"] != event.connection:
                cactus.send(other["id"], line)
        return line
```

Between two messages no instance is held, so an idle client costs no container. Calls of one
connection never overlap. The session is saved before the reply is sent, and only when the call
succeeds. A failed call sends the client `{"error": {"code": ..., "message": ...}}` and the connection
stays open.

`cactus.connections`, `cactus.send` and `cactus.disconnect` reach the open connections of the same
project and environment, from any function with `network="cactus"`. Sending to a client that left is a
`CactusError` with status 404.

With `stateful=True` one call has the whole connection, in an instance of its own. Use it when the state
does not fit in a session, or when the function sends several messages at a time.

```python
from cactuskit import ApiProtocol, Resources, Socket, cactuize

@cactuize(protocol=ApiProtocol.WS, stateful=True, resources=Resources(timeout="1h"))
def counter(socket: Socket):
    for count, message in enumerate(socket, 1):  # ends when the client leaves
        socket.send(f"{count}: {message}")
```

In `async` code, use `async for`. `auth` runs at connect only, and middlewares cannot be used.

The function's `timeout` limits the whole connection, so set one that is long enough. A function has 20
stateful connections at most per environment by default (`websocket.max_stateful`).

A browser cannot send a token when it opens a WebSocket, so it only reaches functions with
`visibility` `public`. Every connection ends when Cactus restarts, so clients have to reconnect. The [platform's guide](https://github.com/cactus-platform/cactus/blob/main/docs/realtime.md)
has the limits and close codes.

## Calling other functions

```python
from cactuskit import cactuize, cactus

@cactuize(network="cactus")
def report(text: str):
    return cactus.call("text-tools/prod/count", {"text": text})
```

A name without `/` is a function of the same project and environment. The other function has to accept
the caller in its `visibility`. If it is in another project, the caller also needs the scope
`cactus.v1.function.invoke@text-tools/prod/count`.

## Schedules, queues and workflows

```python
from cactuskit import cactuize, cactus, chain, cron, http, parallel, queue

@cactuize(triggers=[cron("0 3 * * *", "Europe/Paris")])
def clean(): ...

@cactuize(triggers=[queue("mail")], retries=5, on_error=[queue("alerts")])
def send(to: str): ...

@cactuize(network="cactus", triggers=[http("POST")])
def order(to: str):
    return {"run": cactus.enqueue("mail", {"to": to}, delay=60)}

process = chain("validate", "charge", parallel("send_receipt", "update_stock"), triggers=[queue("orders")])
```

Nobody waits for these: each is a Run, which Cactus tries again when it fails. `current_run()` tells a function
which one it works for. In a chain, every function gets the result of the one before as its input.

A webhook starts a function too. Another service, such as GitHub, calls `POST /<function>` of an environment, and Cactus
checks its signature with the secret in the environment variable that you name:

```python
from cactuskit import cactuize, webhook

@cactuize(triggers=[webhook("github", secret="GITHUB_SECRET")])
def on_push(payload: dict, event: str): ...
```

The first argument is `github`, `stripe`, or `standard` for services that follow
[Standard Webhooks](https://www.standardwebhooks.com). The function declares those it wants of
`payload`, `event` and `delivery`.

With `workflow=True` a function is a workflow itself. It runs again from the top after every step, so it must ask
for the same steps each time, and do everything else in functions that it calls:

```python
from cactuskit import StepError, cactuize, http, step

@cactuize(workflow=True, triggers=[http("POST", "/")])
def buy(order_id: str, amount: int):
    payment = step.call("charge", {"id": order_id}, retries=3)
    if amount > 1000:
        step.wait_for("approval", timeout="3d")
    try:
        step.call("ship", {"id": order_id})
    except StepError:
        step.call("refund", {"payment": payment["id"]})
```

A workflow can also be a file in `workflows/`, with conditions, waits and error handling. `cactus.send_event(run, "approval",
{"by": "ada"})` ends one of its waits. The [platform's documentation](https://github.com/cactus-platform/cactus/blob/main/docs/workflows.md)
describes them.
