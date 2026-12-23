# Adding a runtime

A language joins Cactus in two repositories: this one holds what its users see, and
[cactus](https://github.com/cactus-platform/cactus) holds what the platform runs. Read the
[contract](../contract/README.md) first. It fixes what a function means; the syntax is up to the
language.

1. **Choose the declaration** its developers would expect, and whether it needs a library. Python and
   Node.js have one; in Go a comment is enough.
2. **Library**, in `<language>/` here. It only records the declaration, and passes every case of
   `contract/cases`. If it has checks (`auth`, `middlewares`), it refuses to load when
   `CACTUS_TARGET` is set and `CACTUS_SHIM_FEATURES` does not list them.
3. **Detector**, in `build/discovery` of cactus: recognises a project and its version. Mind the
   order: a Python project may hold a `package.json`.
4. **Analyzer**, in `build/lookup`: turns the source into the neutral form without running it. Write
   the shared program in `testdata/conformance/<language>` and pass `conformance.Run`.
5. **Shim and adapter**, in `build/factory`: the program that runs one function, and its image. Pass
   `shimtest.Run`. The same input must always render the same files.
6. **Register** the three in `cmaestro-api/internal/bootstrap/collection/services.go`, then add a demo
   and a section to the smoke test.
7. **Document it** in `docs/<language>.md`, with the outline of the other guides and examples that
   run in the tests.

It is done when both suites pass and its guide is complete. Core cannot be partial; the extended
features can come later.

For a new version of an existing language, see [versions](versions.md).
