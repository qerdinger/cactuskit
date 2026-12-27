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
    triggers: [http("GET", "/{id}"), http("DELETE", "/{id}")],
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
| `triggers` | what starts it: `http`, [`cron` and `queue`](#schedules-queues-and-workflows), instead of `method` and `path`. Formerly `entries` | |
| `retries`, `onSuccess`, `onError` | about Runs: how often to try again, and where the result goes | `3` for a queue or a webhook, else `0` |
| `workflow` | the function asks for [steps](#schedules-queues-and-workflows) | `false` |
| `raw` | the handler takes the request itself | `false` |
| `memory`, `cpu`, `timeout`, `maxConcurrency` | limits | platform limits, 30s |
| `warm` | instances kept alive per environment, 16 at most | `0` |
| `cache`, `vary` | how long a reply to `GET` is kept, such as `"5m"`, and the request headers it depends on | none |
| `websocket`, `stateful` | serves a [WebSocket](#websockets); `stateful` gives each connection an instance | off |
| `network` | `"isolated"`, `"cactus"` to call other functions and Cactus, or `"full"` for the internet as well | `"isolated"` |
| `visibility` | who may call it: `"public"`, `"project"`, `"private"`, a pattern such as `"shop/prod/*"`, or a list | `"public"` |
| `scopes` | what it may do on Cactus, such as `"cactus.v1.project.list@*"` | none |
| `attributes` | marks for other projects, which Cactus does not interpret | none |
| `auth` | a check that allows the call or not | none |
| `middlewares` | what runs around the function | none |
| `id`, `renamedFrom` | keep a function's history through a rename | |

Values are read without running your code, so write them out: `warm: 2`, not `warm: count`.

### Groups

With an object instead of a handler, `cactuize` declares a group of functions with common options.
These are `Admin.list` and `Admin.remove`, served at `/admin/list` and `/admin/remove/{id}`:

```ts
import { cactuize, type AuthCheck } from "cactuskit";

const isAdmin: AuthCheck = (request) => request.headers.get("x-api-key") === process.env.ADMIN_KEY;

export const Admin = cactuize({ prefix: "admin", auth: isAdmin, memory: "256Mi" }, {
  list: cactuize({}, () => ["ada"]),
  remove: cactuize({ method: "DELETE", path: "/{id}", warm: 1 }, ({ id }: { id: string }) => ({ removed: id })),
});
```

What a function says itself wins. The middlewares of the group run first, and attributes are merged.
`prefix` is the group's name in lower case by default. What is about one function, such as `triggers`, is an
error on a group. Functions of a group share no memory: each has instances of its own.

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

Default exports, CommonJS declarations, Bun and Deno are not supported.
`.jsx` and `.tsx` files are ignored.

| Code | Problem | Fix |
|---|---|---|
| `JS001` | syntax error | fix the line given |
| `JS002` | `middlewares` is not a list of names and `parallel(...)` groups | name the functions |
| `JS003` | the function is not exported by name, or a member of a group is not declared | `export const name = cactuize(...)` |
| `JS004` | unknown option | check the table above |
| `JS005` | an option's value cannot be read | write it as a literal |
| `JS006` | the name cannot be used | letters, digits and single underscores |
| `JS007` | two functions have the same name, ignoring case | rename one |
| `JS008` | `cactuize` does not get the options and one function or group | see section 2 |
| `JS009` | the handler takes a `Request` without `raw: true` | add it |
| `JS010` | TypeScript that Node.js cannot run | see section 1 |
| `JS011` | an import names no file | write its path with the extension |
| `JS012` | `package.json` is not valid, or its lockfile is missing | run `npm install` |
| `JS013` | `import` in a project of type `commonjs` | `"type": "module"` |
| `JS014` | the functions of a `chain` cannot be read | write their names out |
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

## WebSockets

With `websocket: true`, connect, every message and disconnect are calls of the function. What it returns
is sent to the client: text and bytes as they are, other values as JSON, nothing for `undefined`.
`session` is an object that lasts until the client leaves. Change its fields.

```ts
import { cactuize, cactus } from "cactuskit";

export const chat = cactuize<{ name?: string }>(
  { websocket: true, path: "/{room}", network: "cactus" },
  async ({ type, connection, message, session, query }) => {
    if (type === "connect") {
      if (!query.name) return new Response("who are you?", { status: 400 }); // refuses the client
      session.name = query.name;
    }
    if (type !== "message") return undefined;
    const line = `${session.name}: ${message}`;
    const others = (await cactus.connections("chat")).filter((c) => c.id !== connection);
    await Promise.allSettled(others.map((c) => cactus.send(c.id, line)));
    return line;
  },
);
```

Between two messages no instance is held, so an idle client costs no container. Calls of one
connection never overlap. The session is saved before the reply is sent, and only when the call
succeeds. A failed call sends the client `{"error": {"code": ..., "message": ...}}` and the connection
stays open.

`cactus.connections`, `cactus.send` and `cactus.disconnect` reach the open connections of the same
project and environment, from any function with `network: "cactus"`. Sending to a client that left is a
`CactusError` with status 404.

With `stateful: true` one call has the whole connection, in an instance of its own. Use it when the state
does not fit in a session, or when the function sends several messages at a time.

```ts
import { cactuize } from "cactuskit";

export const counter = cactuize({ websocket: true, stateful: true, timeout: "1h" }, async (socket) => {
  let count = 0;
  for await (const message of socket) socket.send(`${++count}: ${message}`); // ends when the client leaves
});
```

`auth` runs at connect only, and middlewares cannot be used.

The function's `timeout` limits the whole connection, so set one that is long enough. A function has 20
stateful connections at most per environment by default (`websocket.max_stateful`).

A browser cannot send a token when it opens a WebSocket, so it only reaches functions with
`visibility` `public`. Every connection ends when Cactus restarts, so clients have to reconnect. The [platform's guide](https://github.com/cactus-platform/cactus/blob/main/docs/realtime.md)
has the limits and close codes.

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

## Schedules, queues and workflows

```ts
import { cactuize, cactus, chain, cron, http, parallel, queue } from "cactuskit";

export const clean = cactuize({ triggers: [cron("0 3 * * *", "Europe/Paris")] }, () => undefined);

export const send = cactuize(
  { triggers: [queue("mail")], retries: 5, onError: [queue("alerts")] },
  ({ to }: { to: string }, { run }) => console.log(`mail to ${to}, attempt ${run?.attempt}`),
);

export const order = cactuize({ network: "cactus", triggers: [http("POST")] }, async ({ to }: { to: string }) => ({
  run: await cactus.enqueue("mail", { to }, { delay: 60 }),
}));

export const process = chain(["validate", "charge", parallel("sendReceipt", "updateStock")], {
  triggers: [queue("orders")],
});
```

Nobody waits for these: each is a Run, which Cactus tries again when it fails. `run` in the context tells a
function which one it works for. Other functions are given by their names. In a chain, every function gets the
result of the one before as its input.

A webhook starts a function too. Another service, such as GitHub, calls `POST /<function>` of an environment, and Cactus
checks its signature with the secret in the environment variable that you name:

```ts
import { cactuize, webhook, type Webhook } from "cactuskit";

export const onPush = cactuize(
  { triggers: [webhook("github", "GITHUB_SECRET")] },
  ({ event, payload }: Webhook<{ ref?: string }>) => console.log(event, payload.ref),
);
```

The first argument is `github`, `stripe`, or `standard` for services that follow
[Standard Webhooks](https://www.standardwebhooks.com). The function gets `payload`, `event`
and `delivery`.

With `workflow: true` a function is a workflow itself. It runs again from the top after every step, so it must ask
for the same steps each time, and do everything else in functions that it calls:

```ts
import { cactuize, http, step, StepError } from "cactuskit";

export const buy = cactuize(
  { workflow: true, triggers: [http("POST", "/")] },
  async ({ id, amount }: { id: string; amount: number }) => {
    const payment = await step.call("charge", { id }, { retries: 3 });
    if (amount > 1000) await step.waitFor("approval", { timeout: "3d" });
    try {
      await step.call("ship", { id });
    } catch (e) {
      if (!(e instanceof StepError)) throw e;
      await step.call("refund", { payment: payment.id });
    }
  },
);
```

- A step begins when it is asked for, so `Promise.all` runs several at the same time.
- Do not use `Promise.race` with steps: the next time, all that have ended look equally fast.
- The workflow ends after all of its steps, also those that nobody awaits.
- Do not wait for a timer, a file or a request between two steps: that belongs in a function.

A workflow can also be a file in `workflows/`, with conditions, waits and error handling. `cactus.sendEvent(run, "approval",
{ by: "ada" })` ends one of its waits. The [platform's documentation](https://github.com/cactus-platform/cactus/blob/main/docs/workflows.md)
describes them.
