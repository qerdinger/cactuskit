# Changelog

## Unreleased

- `triggers` says what starts a function. `entries` still works, and is deprecated.

## 0.3.0

- `cache` keeps replies, and `vary` names the headers they depend on.
- `events(...)` answers with an event stream of what an iterator yields, `ServerEvent` included.
- `websocket: true` serves a WebSocket: every message is a call, and `session` lasts between them. With
  `stateful: true` one call has the whole connection.
- `cactus.connections`, `cactus.send` and `cactus.disconnect` reach open WebSockets.

## 0.2.0

- `visibility`, `scopes`, `attributes` and `network: "cactus"`.
- `cactus.call` calls another function, and `cactus.request` the Cactus API.

## 0.1.0

- `cactuize`, `http` and `parallel`, with types for options, middlewares and the context.
