# cactuskit

The libraries, documentation and shared contract for writing functions on the
[Cactus platform](https://github.com/cactus-platform/cactus).

| | Declared with | Library | Guide |
|---|---|---|---|
| Python | `@cactuize()` | [`python/`](python), required | [docs/python.md](docs/python.md) |
| Node.js | `cactuize({}, handler)` | [`node/`](node), required | [docs/node.md](docs/node.md) |
| Go | `//cactus:function` | [`go/`](go), optional | [docs/go.md](docs/go.md) |

- [`contract/`](contract): what a function means in every language, and the cases every library
  passes.
- [docs/adding-a-runtime.md](docs/adding-a-runtime.md): how to support another language.
- [docs/versions.md](docs/versions.md): supported versions and compatibility.

Installing the Python library from git needs its folder:
`pip install "git+https://github.com/qerdinger/cactuskit#subdirectory=python"`.

The name of the "cactuize" decorator comes from an inspiration of
[@khalidbelk](https://github.com/khalidbelk).

[MIT](LICENSE)
