# Node.js on Cactus

Same outline for every runtime: [Python](python.md) · [Node.js](node.md) · [Go](go.md)

## 1. Quick start

`package.json` with `"type": "module"`, and `app.ts` (or `app.js`, without the types):

```ts
import { cactuize } from "cactuskit";

export const hello = cactuize({}, ({ name = "world" }: { name?: string }) => ({ hello: name }));
```

```sh
cactus deploy . --name my-project
cactus invoke prod "hello?name=ada"      # {"hello":"ada"}
```

`cactuskit` is added to the image for you. Install it for your editor and tests:
`npm install --save-dev cactuskit`.

TypeScript runs as is, without a build step: Node.js removes the types. Imports therefore name the
real file (`./orders.ts`), and enums, decorators, namespaces with values, constructor parameter
properties and `tsconfig` paths do not work. Types are not checked by a deploy; run `tsc --noEmit`
yourself, with `erasableSyntaxOnly` and `allowImportingTsExtensions`.

## 2. Declaring functions

A function is an exported constant declared with `cactuize(options, handler)`. The export's name is
the function's name, and it is served below it: `/hello`.

```ts
import { cactuize, http } from "cactuskit";

export const create = cactuize({ method: "POST" }, (order: { product: string }) => ({ created: order }));

export const item = cactuize(
  {
    entries: [http("GET", "/{id}"), http("DELETE", "/{id}")],
    memory: "256Mi",
    cpu: "500m",
    timeout: "5s",
    maxConcurrency: 10,
    warm: 1,
    network: "full",
  },
  ({ id }: { id: string }) => ({ id }),
);
```

| Option | Meaning | Default |
|---|---|---|
| `method`, `path` | the HTTP route | `GET`, `/` |
| `entries` | several routes, instead of `method` and `path` | |
| `raw` | the handler takes the request itself | `false` |
| `memory`, `cpu`, `timeout`, `maxConcurrency` | limits | platform limits, 30s |
| `warm` | instances kept alive per environment, 16 at most | `0` |
| `cache`, `vary` | how long a reply to `GET` is kept, such as `"5m"`, and the request headers it depends on | none |
| `network` | `"isolated"`, `"cactus"` to call other functions and Cactus, or `"full"` for the internet as well | `"isolated"` |
| `visibility` | who may call it: `"public"`, `"project"`, `"private"`, a pattern such as `"shop/prod/*"`, or a list | `"public"` |
| `scopes` | what it may do on Cactus, such as `"cactus.v1.project.list@*"` | none |
| `attributes` | marks for other projects, which Cactus does not interpret | none |
| `auth` | a check that allows the call or not | none |
| `middlewares` | what runs around the function | none |
| `id`, `renamedFrom` | keep a function's history through a rename | |

Values are read without running your code, so write them out: `warm: 2`, not `warm: count`.

## 3. Inputs

The first argument holds the fields of the JSON body; without a body, those of the query string, as
text. A path parameter wins over a field of the same name. The types you write are documentation and
are not checked at run time, so validate what you do not trust.

The second argument is the context: `id` of the call, path `params`, the `request`, and the `state`
left by middlewares.

## 4. Outputs, status codes and errors

Any JSON value is a 200, and nothing at all is `null`. Return a standard `Response` to choose the
status:

```ts
import { cactuize } from "cactuskit";

export const find = cactuize({}, async ({ id }: { id: string }) => {
  if (id !== "1") return Response.json({ error: "no such item" }, { status: 404 });
  return { id };
});
```

An exception is a 500 with a generic message. The stack goes to the logs. A rejected promise that
nothing awaits also fails the call, and replaces the instance.

## 5. Raw HTTP

With `raw: true` the handler takes a standard `Request` and returns a `Response`. It then serves
every method and path below the function's name, unless you say otherwise.

```ts
import { cactuize } from "cactuskit";

export const web = cactuize({ raw: true }, async (request) => {
  const { pathname } = new URL(request.url);
  if (request.method === "PUT") return Response.json({ received: (await request.arrayBuffer()).byteLength });
  return new Response(`<p>${pathname}</p>`, { headers: { "content-type": "text/html" } });
});
```

Responses are not streamed and hold 6 MiB at most, and `Set-Cookie` is not forwarded.

### Auth and middlewares

`auth` returns `true` to allow the call. Otherwise the caller gets a 401 and nothing runs. A
middleware runs around the function: it returns `next(request)`, or its own `Response`.

A list runs in order. `parallel(...)` runs independent checks at the same time, so waiting for them
costs as much as the slowest instead of their sum. They take no `next`: a `Response` refuses the
call, and any other value is kept in `state` under the check's name.

```ts
import { cactuize, parallel, type AuthCheck, type Check, type Middleware } from "cactuskit";

const hasKey: AuthCheck = (request) => request.headers.get("x-api-key") === process.env.API_KEY;

const timed: Middleware = async (request, next) => {
  const start = performance.now();
  const response = await next(request);
  console.log(`took ${performance.now() - start} ms`);
  return response;
};

const loadUser: Check = (request) => {
  const name = request.headers.get("x-user");
  return name ? { name } : Response.json({ error: "who are you?" }, { status: 401 });
};

const checkQuota: Check = async () => 10;

export const me = cactuize(
  { auth: hasKey, middlewares: [parallel(loadUser, checkQuota), timed] },
  (_input, { state }) => state.loadUser,
);
```

- The function runs only if every check passes. An exception in one is a 500.
- If several refuse, the first in the list answers.
- To read a raw body in a middleware and still pass it on, read `request.clone()`.
- A unit test that calls the function directly skips both `auth` and the middlewares.

## 6. Logs and debug

Everything printed is a log line of its call: `cactus logs --function hello`. Outside production,
`cactus invoke --debug` shows the error and its stack.

## 7. Dependencies and versions

Dependencies come from `package.json` and need a `package-lock.json`: they are installed with
`npm ci --omit=dev`. Their install scripts run, the project's own do not. pnpm, yarn, workspaces,
`file:` and git dependencies are not supported yet, and packages without a prebuilt binary for Linux
cannot be compiled.

Node.js 24 is the default. `engines.node` chooses between 22, 24 and 26, and `runtime: node22` in
`cactus.yaml` wins over it. See [versions](versions.md).

## 8. Environment variables and secrets

They are ordinary variables, read with `process.env` and declared per environment in `cactus.yaml`:

```yaml
env:
  prod:
    GREETING: hello
    API_KEY: { secret: true }
```

`cactus env set API_KEY --env prod` stores the secret, read from standard input. A deploy fails while
one is missing. A changed secret reaches new instances within about a minute.

## 9. Cold starts, `warm` and concurrency

The first call starts an instance; it then stays for five minutes. Create clients at the top of the
file: that runs once per instance, not per call. `warm: N` keeps N instances ready. Fewer and smaller
dependencies start faster.

An instance serves one call at a time, `async` included, so ten calls at once need ten instances.
Work left running after the reply is not supported.

## 10. Testing locally

A declared function is still a function. Test it with `node --test`:

```ts
import assert from "node:assert/strict";
import { test } from "node:test";
import { cactuize, type Context } from "cactuskit";

const hello = cactuize({}, ({ name }: { name: string }) => ({ hello: name }));

test("hello", () => {
  assert.deepEqual(hello({ name: "ada" }, {} as Context), { hello: "ada" });
});
```

## 11. Limits and error codes

Controllers, default exports, CommonJS declarations, streaming, Bun and Deno are not supported.
`.jsx` and `.tsx` files are ignored.

| Code | Problem | Fix |
|---|---|---|
| `JS001` | syntax error | fix the line given |
| `JS002` | `middlewares` is not a list of names and `parallel(...)` groups | name the functions |
| `JS003` | the function is not exported by name | `export const name = cactuize(...)` |
| `JS004` | unknown option | check the table above |
| `JS005` | an option's value cannot be read | write it as a literal |
| `JS006` | the name cannot be used | letters, digits and single underscores |
| `JS007` | two functions have the same name, ignoring case | rename one |
| `JS008` | `cactuize` does not get the options and one function | see section 2 |
| `JS009` | the handler takes a `Request` without `raw: true` | add it |
| `JS010` | TypeScript that Node.js cannot run | see section 1 |
| `JS011` | an import names no file | write its path with the extension |
| `JS012` | `package.json` is not valid, or its lockfile is missing | run `npm install` |
| `JS013` | `import` in a project of type `commonjs` | `"type": "module"` |
| `CFG130` | `middlewares` in `cactus.yaml` | declare them in code |

## Sending events and other streams

`events` sends an event stream (Server-Sent Events) of what an iterator yields, which browsers read
with `EventSource`. Every value is one event: text as it is, anything else as JSON.

```ts
import { cactuize, events, ServerEvent } from "cactuskit";
import { setTimeout as wait } from "node:timers/promises";

async function* percents(job: string) {
  for (let percent = 0; percent <= 100; percent += 10) {
    yield new ServerEvent({ job, percent }, { event: "progress", id: String(percent) });
    await wait(1000);
  }
}

export const progress = cactuize({ timeout: "15m" }, ({ job }: { job: string }) => events(percents(job)));
```

A `Response` with a `ReadableStream` is sent in parts when its content type is `text/event-stream` or
`application/x-ndjson`, or when it has the header `X-Accel-Buffering: no`. Any other is sent at once.

The function's `timeout` limits the whole stream, so set one that is long enough. An open stream holds an
instance, and a function has 20 of them at most per environment by default (`stream.max_open`). When
the client leaves, the instance is stopped. With `cache`, a reply is never sent in parts.

## Calling other functions

```ts
import { cactus, cactuize } from "cactuskit";

export const report = cactuize({ network: "cactus" }, ({ text }: { text: string }) =>
  cactus.call("text-tools/prod/count", { text }),
);
```

A name without `/` is a function of the same project and environment. The other function has to accept
the caller in its `visibility`. If it is in another project, the caller also needs the scope
`cactus.v1.function.invoke@text-tools/prod/count`.
