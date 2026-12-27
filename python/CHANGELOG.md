# Changelog

## Unreleased

### Added

- `@cactuize` on a class sets the defaults of its methods, now also `visibility`, `scopes`, `auth`, `warm` and
  `attributes`. A check on a class needs a platform that runs it: others are refused.
- `triggers=[...]` says what starts a function. `entries=` still works.
- `@cactuize` works without parentheses.
- `cron("0 3 * * *", "Europe/Paris")` and `queue("mail")` start a function, and `cactus.enqueue` puts work in a
  queue, now or after a `delay`. `retries`, `on_success` and `on_error` say what happens next, and
  `current_run()` tells which Run it is. They need a platform with a scheduler.
- `chain("a", "b", parallel("c", "d"))` makes a workflow of functions, and `cactus.send_event` ends a wait of one.
- `webhook("github", secret="GITHUB_SECRET")` starts a function for what another service sends, once its signature is
  checked. It took a `target` before, and no platform accepted it.
- `workflow=True` makes a workflow of a function, with `step.call`, `step.start`, `step.wait_for`, `step.sleep` and `StepError`.

### Changed

- `exits`, `then`, `pre` and `post` never had an effect, and are refused.

### Deprecated

- `@cactuize_controller`: use `@cactuize(prefix=...)`.

## 0.6.0

### Added

- `cache="5m"` keeps replies, and `vary` names the headers they depend on.
- A function that yields answers with an event stream. `events(...)` and `ServerEvent` give more
  control, and `Response` takes an iterator, to send any other body in parts.
- `protocol=ApiProtocol.WS` serves a WebSocket: every message is a call with a `SocketEvent`, and its
  `session` lasts between them. With `stateful=True` one call has the whole connection, as a `Socket`.
- `cactus.connections`, `cactus.send` and `cactus.disconnect` reach open WebSockets.

### Changed

- `protocol=ApiProtocol.WS` had no effect. Such a function now takes WebSockets, and no plain requests.

## 0.5.0

### Added

- `visibility`, `scopes` and `attributes`, and `network="cactus"`.
- `cactus.call("project/environment/function", {...})` calls another function, and `cactus.request`
  the Cactus API.

### Changed

- `labels=` never did anything and is refused: use `attributes={...}`.

## 0.4.0

### Security

- A failed `auth` check answers **401**. It used to answer 200 with the text "Authentication
  required". The function did not run in either case.

### Added

- `async def` functions, `auth` checks and middlewares.
- `middlewares=[...]` run around the function, in order or at the same time with `parallel(...)`.
  They need a Cactus platform that runs them; an older one refuses to start the function.
- `auth` may take the request. `context()` returns it to functions that do not take it.
- Functions may return any JSON value: lists, numbers, booleans and `None` as well.

### Changed

- Input that does not fit the function's arguments is a 400, no longer a 500.
- A `TypeError` raised by the function is a generic 500 that no longer shows its message.
- Options the platform does not act on yet warn when they are used.
- `middleware=` was never run and is refused: use `middlewares=[...]`.
- The code moved to `python/` in the repository. Installing from git needs
  `#subdirectory=python`. `cactuskit.cactuskit` and `cactuskit.spec` still import, for one release.

## 0.3.0

- `Request` and `Response` for raw HTTP functions, and all HTTP methods.
