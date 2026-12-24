# Versions

| Runtime | Default | Pinned with | Library |
|---|---|---|---|
| Python | 3.12 | `runtime: python3.12` in `cactus.yaml` | `cactuskit` on PyPI |
| Node.js | 24 | `engines.node` in `package.json`, or `runtime: node24` | `cactuskit` on npm |
| Go | the `go` line of `go.mod` | `go.mod` | optional, `github.com/qerdinger/cactuskit/go` |

## A new language version

1. Run the analyzer conformance suite and the shim suite on it.
2. Add it here, and publish its base image if the runtime has one (Python).
3. Change the default in a separate release. Projects that pinned a version keep it.

## A new library version

Each library follows [semantic versioning](https://semver.org) on its own, with tags `python-v1.2.3`,
`node-v1.2.3` and `go/v1.2.3`. Projects pin libraries, so the platform keeps running the older ones.

| Library | Since | Brings |
|---|---|---|
| Python 0.6 | contract 1 | caching, event streams, WebSockets |
| Python 0.5 | contract 1 | visibility, scopes, attributes, calling Cactus |
| Python 0.4 | contract 1 | async, middlewares, `auth` answering 401 |
| Python 0.3 | | raw HTTP |
| Node.js 0.3 | contract 1 | caching, event streams, WebSockets |
| Node.js 0.2 | contract 1 | visibility, scopes, attributes, calling Cactus |
| Node.js 0.1 | contract 1 | everything else in its guide |

A library that needs something newer than the platform refuses to start with a message saying so. It
never skips a check silently.

## A new contract version

The [contract](../contract/README.md) is at version 1. Optional additions keep the number. Removing a
field or changing its meaning raises it, and both versions are then supported for an announced time.
Changes land in this order: cases, platform, libraries.
