# The cactuskit contract, version 1

What a function means on Cactus, whatever language it is written in. Each language keeps its own
syntax: a decorator in Python, a wrapper in Node.js, a comment in Go.

Two formats connect a language to the platform:

- the **neutral form**, which an analyzer reads from the source when a project is deployed;
- the **wire protocol**, which a shim speaks with the platform while a function runs.

## Core: every language has it

### Declaring

| Option | Meaning | Default |
|---|---|---|
| `method`, `path` | the HTTP route, below the function's name | `GET`, `/`; `ANY`, `/{path...}` for a raw handler |
| `memory`, `cpu` | limits, as Kubernetes quantities (`128Mi`, `500m`) | the platform's |
| `timeout` | per call, cold start included (`5s`) | `30s` |
| `max_concurrency` | calls at the same time; more get a 429 | unlimited |
| `warm` | instances kept alive per environment, 16 at most | `0` |
| `cache`, `vary` | how long a reply to `GET` is kept (`5m`), and the request headers it depends on; the function gets no other header | none |
| `websocket`, `stateful` | serves a WebSocket at `path`; `stateful` gives each connection an instance of its own | off |
| `network` | `isolated`, `cactus` for Cactus alone, or `full` for the internet as well | `isolated` |
| `visibility` | who may call: `public`, `project`, `private`, patterns of functions, or a list | `public` |
| `scopes` | what the function may do on Cactus: `action@pattern`, or `cactus.role.name@pattern` | none |
| `attributes` | marks for other projects: text, numbers, booleans, lists of text, nested at will | none |
| `id`, `renamed_from` | keep a function's history through a rename | |

- A function is a named, top-level function. Names are unique in a project, ignoring case.
- An argument has a name, a type (`string`, `number`, `bool`, `object`, `array` or `any`) and may be
  required.
- The analyzer never runs user code. An option it does not know, or a value it cannot read, is an
  error with a file and a line. Nothing is dropped silently.
- A library offers only what the platform acts on.
- A dot in the name of an attribute is one level: `{"a.b": 1}` and `{"a": {"b": 1}}` are the same.
- The documentation of a function in the code (docstring, JSDoc, Go comment) is its description.

### Running

- **Input**: the fields of the JSON body, or of the query string without a body, are the handler's
  input. A path parameter wins over a field of the same name.
- **Output**: any JSON value is a 200. The language's natural response type sets another status.
- **Raw HTTP**: a handler may take the request itself (method, path, query, headers, body bytes,
  path parameters) and choose status, headers and body.
- **In parts**: a response can be sent while the handler still writes it. Each language uses what is
  natural to it: an iterator, a `ReadableStream`, a flush. An event stream (`text/event-stream`) of
  values has a helper: text is sent as it is, anything else as JSON.
- **WebSockets**: connect, every message and disconnect are ordinary calls, one at a time per
  connection. What the handler returns is sent to the client. A `session`, any JSON object, lasts from
  one call to the next, until the connection ends. With `stateful` one call has the whole connection:
  it receives and sends as it likes, in an instance of its own, and its `timeout` limits all of it.
- **Async** handlers are awaited, in languages that have them. An instance serves one call at a time.
- **Errors**: a thrown error is a 500 with a generic message. Details only appear in debug mode.
- **Logs**: whatever is printed is a log line of the current call and never corrupts a reply.

### Calling Cactus

A library has a helper to call other functions by name (`project/environment/function`, or `function`
alone in the same project and environment) and to send requests to the Cactus API.

It also has helpers to list, write to and close the open WebSockets of the caller's own project and
environment: `GET /connections?function=`, `POST /connections/{id}` with `{"text"}` or `{"data"}` (base64),
and `DELETE /connections/{id}?code=&reason=`.

It has one more to put work in a queue of the same project and environment: `POST /runs` with `{"queue", "input",
"delay"}`, the delay in seconds. The answer is `{"id"}`, that of the Run.

And one to send an event to a workflow of that environment, which ends a wait: `POST /runs/{id}/events/{event}`, any
JSON as its body.

- The address is in `CACTUS_API`, which functions have with `network` `cactus` or `full`.
- The proof of who calls is the event's `identity`, sent as `X-Cactus-Token`. It is only valid for the
  current call. The shim hands it to the library, not to the handler: in
  `cactuskit.platform._pass` (Python), `globalThis[Symbol.for("cactus.pass")]` (Node.js), or the call's
  context under `"cactus.pass"` (Go).
- A helper sends it to that address only: no redirects, no proxy.

## Extended: optional, and the same wherever it exists

- **`triggers`**: a list of what starts the function, instead of `method` and `path`. `entries` is its
  former name, and still accepted; both together are an error.
- **Queued triggers** start a function without anyone waiting. Each occurrence is a *Run*, which lasts until it
  succeeds or finally fails:
  - `cron(schedule, timezone)`: five fields or `@daily` and the like, in UTC unless a time zone is named. The
    function has no required argument. A schedule does not overlap with itself, and runs once after a downtime.
  - `queue(name)`: the function takes what was put in the queue of its environment. A queue has one function.
  - `webhook(provider, secret, path)`: another service calls `POST` at the path, below the function's name. `provider` says how
    it signs: `github`, `stripe`, or `standard` for [Standard Webhooks](https://www.standardwebhooks.com). `secret` is the name of the
    environment variable with the secret, never the secret itself. The platform checks the signature, answers a 202 with `{"run"}` and starts the
    function with `payload` (the body, any JSON), `event` (its type) and `delivery` (its id). The function declares those that it wants.
    The same delivery starts one Run, however often it is sent.
  - `retries`: how often a Run is tried again after an error: 3 by default for a queue and a webhook, 0 otherwise. The waits
    grow from 10 seconds to an hour. A 429 or 503 means busy, and is not counted.
  - `on_success`, `on_error`: a list of queues and functions of the same environment that get the result. On
    success the input is the result, or `{"result": ...}` when it is no object. On error it is
    `{"error": {"code", "message"}, "function", "run", "input"}`.
  - A function without a request trigger is `private` by default. `auth` is about requests and does not run.
    Middlewares are refused.
  - **At least once**: after a crash a Run may be tried again, with the same id. A function that must not do
    something twice records the id.
- **Workflows** are several calls whose progress is saved. A file of `workflows/` is one, in every language. In code,
  `chain(...)`, which a language need not have, takes functions, by themselves or by name, and `parallel(...)` groups. Each step has the name of its
  function, with `_` for what is no letter or digit, and `_2` when the name is taken. It gets the result of the one
  before, and after a group an object with the result of each. The result of the last is that of the workflow.
  A chain is deployed under the name it is assigned to. It has triggers, `visibility`, `on_success`, `on_error`, `id`
  and `renamed_from`, and is started like a function: a request is answered with a 202 and `{"run"}`.
- **`workflow`**: the function is a workflow itself, and asks for steps while it runs: call a function, start one
  without waiting for it, wait for an event, sleep. It stops when it needs a result that is not there yet, and later runs
  again from the top. Its default method is `POST`, and `auth`, middlewares, `cache`, raw requests and WebSockets are
  errors. `replays/` has cases.
  - A step has a name: one that is given, or its function or event with `_` for what is no letter or digit, or `sleep`. When
    it is taken, `_2`, `_3` and so on follow.
  - A failed step is an error of its own kind in the language. When nobody catches it, the workflow fails for good.
  - What stops the function does not look like an error to user code, as far as the language allows. Whether it
    stopped is a flag, so that code which hides the signal changes nothing. After that no step is asked for.
  - The workflow ends after all steps that it began. A failure that nobody looked at counts then.
  - It must ask for every step again that it asked for before, with the same kind and target, or it fails with `replay_mismatch`.
- **Controllers**: a class of functions, declared with the same word as a function. In Node.js it is an object of them, in Go
  a type with a `//cactus:controller` comment. `prefix` is where they
  are served. `visibility`, `scopes`, `auth`, `resources`, `network`, `warm`, `retries`, `on_success` and
  `on_error` are defaults, and a
  value of the method wins. Middlewares of the class run first. Attributes are merged. An option that is
  about one function, such as `triggers`, is an error on a class, and `prefix` on a function.
  - Only decorated methods are deployed, and one that is out of reach is reported, not skipped.
  - Functions share no memory, not even methods of one class: each has instances of its own.
- **`auth`**: a check that allows the call or not. A refused call is a 401, and nothing else runs.
- **Middlewares**, in the function's own instance, after `auth` and before the handler:
  - *chained* ones take the request and `next`, in list order, and return a response;
  - *parallel* groups take the request, all at once. A response refuses the call, the first of the
    list winning; any other value is kept in the request's `state` under the middleware's name;
  - the handler runs only when every one lets the call through, and an exception is a 500;
  - a library and a shim that disagree about middlewares refuse to start. They are never skipped.
- On a WebSocket, `auth` runs at connect only, and middlewares are refused.

## Reserved: named, not available yet

The triggers `graphql`, `cli`, `kafka` and `grpc`: a deploy with one of them fails. `isolation`, `optimize`, `network: scoped`, `debug`, `env` and `secrets` are ignored.
New libraries offer none of them. One leaves this list when the platform
implements it and `cases/` covers it.

## Wire protocol

Newline-delimited JSON on standard input and output. Logs go to standard error.

```
<- {"ready": true, "init_ms": 12.3}
-> {"id": "1", "payload": {...}, "headers": {...}, "params": {...}, "identity": "...", "debug": false,
    "http": {"method": "GET", "path": "/", "query": "", "raw": false, "header": {...}, "body": "base64"}}
<- {"id": "1", "status": 200, "payload": ..., "error": null, "handler_ms": 1.2}
```

- The ready line follows once the function is loaded. `{"ping": true}` is answered with it again.
- `http.header` and `http.body` are only sent to raw handlers. A response whose headers and body the
  function chose carries `"http": {"header": {...}, "body": "base64"}` instead of a payload.
- A handler that writes in parts is only sent in parts when the event has `"stream": true`. Its status
  and headers come first, then the parts, then the usual line, without a payload. An error in that last
  line means that the response is not complete. Without `stream` in the event, the shim collects the
  parts and answers as usual.

  ```
  <- {"id": "1", "stream": {"status": 200, "header": {...}}}
  <- {"id": "1", "chunk": "text"}         or {"id": "1", "chunk64": "base64"}, 1 MiB at most
  <- {"id": "1", "status": 200, "payload": null, "error": null, "handler_ms": 1.2}
  ```

- A WebSocket function gets `"entry": "websocket"`, and what happened as its payload. `query` and `headers`
  are only there at connect, `text` or `data` (base64) only for a message:

  ```
  -> {"id": "1", "entry": "websocket", "payload": {"type": "connect" | "message" | "disconnect",
      "connection": "...", "text": "...", "session": {...}, "query": {...}, "headers": {...}}}
  <- {"id": "1", "status": 200, "payload": ..., "session": {...}, "close": {"code": 1000, "reason": ""}}
  ```

  The reply has `session` only when it changed, `data` (base64) instead of a payload for a binary
  message, and `close` to end the connection. A status of 400 or more at connect refuses the client.
- A stateful one gets a single event, of type `connect`, and more lines during the call. A `stream` line
  accepts the client. Each `chunk` or `chunk64` is one message, and the usual line ends the
  connection. The 1 MiB limit of a part does not apply. Lines for a call that is over are ignored.

  ```
  <- {"id": "1", "stream": {"status": 101}}
  -> {"id": "1", "message": {"text": "..."}}      or {"data": "base64"}
  <- {"id": "1", "chunk": "text"}
  -> {"id": "1", "close": {"code": 1000, "reason": ""}}      once the client left
  ```

- A Run gets `"entry"`: `cron`, `queue`, `webhook`, `step` when a workflow calls it, or `function` when it is a destination or was started by hand. `payload` is
  the input, `{}` for `cron`. There is no `http`, and neither `auth` nor middlewares run. `run` tells about it,
  and the library hands it to the function:

  ```
  -> {"id": "1", "entry": "queue", "payload": {...}, "run": {"id": "...", "attempt": 1, "queue": "mail"}}
  -> {"id": "2", "entry": "cron", "payload": {}, "run": {"id": "...", "attempt": 1, "scheduled_at": "2026-06-01T03:00:00Z"}}
  ```

- A workflow in code also gets `workflow`, with its steps so far in the order they began. `state` is `running`, `succeeded` or `failed`.
  It answers with `suspended` and the new steps when it stopped, even if there are none. `final` says that trying again changes nothing:

  ```
  -> {"id": "1", "entry": "function", "payload": {...}, "run": {...}, "workflow": {"steps": [
      {"name": "charge", "kind": "call", "target": "charge", "state": "succeeded", "result": {...}},
      {"name": "approval", "kind": "wait", "target": "approval", "state": "failed", "error": {"code", "message"}}]}}
  <- {"id": "1", "status": 200, "payload": null, "suspended": true, "steps": [
      {"name": "ship", "kind": "call", "target": "ship", "input": {...}, "retries": 3},
      {"name": "ok", "kind": "wait", "target": "ok", "timeout": 3600}, {"name": "sleep", "kind": "sleep", "timeout": 60}]}
  <- {"id": "1", "status": 500, "payload": null, "final": true, "error": {"code": "replay_mismatch", "message": "..."}}
  ```

- `max_response` in an event is the largest response, in bytes, that is not sent in parts.
- An error is `{"code", "message", "stack"}`, with the stack in debug mode only.
- After a call's last log line and before its reply, the shim writes `\x1fcactus-done <id>` to
  standard error.
- Shims ignore event fields they do not know.

## Cases

`cases/*.json` pair a declaration with its neutral form. Every library that declares functions turns
`options` into `neutral`; `raw` says the handler takes the request. In `middlewares`, a nested list
is a parallel group. Empty fields are left out. With `class` the options are those of a class; languages
without classes of functions skip the case. With `chain` the options are those of a workflow, whose `steps` are functions
and groups. With `runs` it is about Runs; languages that do not have them yet skip it.

## Versions

The contract has a whole number, separate from the libraries' versions. Optional additions keep it.
Removing a field or changing its meaning raises it, and the platform then supports both versions for
an announced time. The order is always: cases, platform, libraries. See
[versions](../docs/versions.md) and [adding a runtime](../docs/adding-a-runtime.md).
