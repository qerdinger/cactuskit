import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { cactuize, http, parallel, type Context, type Middleware, type Options, type SocketEvent } from "../src/index.ts";

const declaration = Symbol.for("cactus.declaration");
const declared = (fn: unknown) => (fn as Record<symbol, any>)[declaration];

test("a declared function is still callable", async () => {
  const hello = cactuize({}, ({ name }: { name: string }) => ({ hello: name }));
  assert.deepEqual(hello({ name: "ada" }, {} as Context), { hello: "ada" });
  const web = cactuize({ raw: true }, async (request) => new Response(request.method));
  assert.equal(await (await web(new Request("http://x"), {} as Context)).text(), "GET");
});

test("one handler can be declared twice", () => {
  const handler = () => 1;
  const a = cactuize({ warm: 1 }, handler);
  const b = cactuize({ warm: 2 }, handler);
  assert.deepEqual([declared(a).warm, declared(b).warm], [1, 2]);
});

test("wrong declarations fail at once", () => {
  assert.throws(() => cactuize({} as Options, undefined as never), TypeError);
  assert.throws(() => parallel(), TypeError);
  assert.throws(() => parallel(() => 1), /named/);
  const check = () => 1;
  assert.throws(() => parallel(check, check), /several/);
});

test("a platform that would skip a check is refused", () => {
  const pass: Middleware = (request, next) => next(request);
  const declare = () => [cactuize({ middlewares: [pass] }, () => 1), cactuize({ auth: () => true }, () => 1)];
  process.env.CACTUS_TARGET = "app.ts:fn";
  try {
    assert.throws(declare, /does not run middlewares/);
    process.env.CACTUS_SHIM_FEATURES = "middlewares";
    assert.throws(declare, /does not run auth/);
    process.env.CACTUS_SHIM_FEATURES = "middlewares,auth";
    declare();
  } finally {
    delete process.env.CACTUS_TARGET;
    delete process.env.CACTUS_SHIM_FEATURES;
  }
});

test("a WebSocket excludes what is about requests", () => {
  const handler = () => undefined;
  const pass: Middleware = (request, next) => next(request);
  assert.throws(() => cactuize({ stateful: true } as Options, handler), /websocket: true/);
  assert.throws(() => cactuize({ websocket: true, middlewares: [pass] }, handler), /middlewares/);
  assert.throws(() => cactuize({ websocket: true, method: "GET" }, handler), /no method/);
});

test("entries is the former name of triggers", () => {
  assert.throws(() => cactuize({ entries: [http("GET")], triggers: [http("GET")] }, () => 1), /former name/);
  assert.equal(declared(cactuize({ entries: [http("GET")] }, () => 1)).entries.length, 1);
});

test("a WebSocket's session and socket are typed", async () => {
  const count = cactuize<{ n?: number }>({ websocket: true }, ({ session }) => (session.n = (session.n ?? 0) + 1));
  assert.equal(count({ session: { n: 1 } } as SocketEvent<{ n?: number }>, {} as Context), 2);
  cactuize({ websocket: true, stateful: true }, async (socket) => {
    for await (const message of socket) socket.send(message);
  });
});

/** The neutral form of a declaration, as the platform's analyzer writes it. */
function neutral(fn: unknown) {
  const { method, path, triggers, raw, middlewares, handler, maxConcurrency, renamedFrom, memory, cpu, timeout, websocket, ...same } =
    declared(fn);
  const routes = websocket ? [{ kind: "websocket", method: "", path: path ?? "/" }] : triggers ?? [http(method ?? (raw ? "ANY" : "GET"), path ?? (raw ? "/{path...}" : "/"))];
  const out: Record<string, unknown> = {
    entries: routes.map((e: { kind: string; method: string; path: string }) => ({
      kind: e.kind,
      params: { ...(e.method ? { method: e.method.toUpperCase() } : {}), path: e.path, ...(raw ? { request: "raw" } : {}) },
    })),
    ...same,
  };
  const limits = Object.fromEntries(
    Object.entries({ memory, cpu, timeout, max_concurrency: maxConcurrency }).filter(([, v]) => v !== undefined),
  );
  if (Object.keys(limits).length) out.resources = limits;
  if (renamedFrom) out.renamed_from = renamedFrom;
  if (middlewares) {
    const names = (m: any) => (m.members ? m.members.map((f: any) => f.name) : [m.name]);
    out.middlewares = middlewares.flatMap(names);
    const groups = middlewares.filter((m: any) => m.members).map(names);
    if (groups.length) out.middleware_groups = groups;
  }
  return out;
}

const cases = new URL("../../contract/cases/", import.meta.url);
for (const file of readdirSync(cases)) {
  test(`contract: ${file}`, () => {
    const { options, raw, runs, class: ofClass, neutral: want } = JSON.parse(readFileSync(new URL(file, cases), "utf8"));
    if (ofClass || runs) return; // Node.js has neither classes of functions nor Runs yet
    const { max_concurrency, renamed_from, triggers, middlewares, ...rest } = options;
    const named = (name: string): any => ({ [name]: () => undefined })[name];
    const own: any = { ...rest };
    if (max_concurrency) own.maxConcurrency = max_concurrency;
    if (renamed_from) own.renamedFrom = renamed_from;
    if (triggers) own.triggers = triggers.map(([m, p]: [any, string]) => http(m, p));
    if (middlewares) own.middlewares = middlewares.map((m: any) => (Array.isArray(m) ? parallel(...m.map(named)) : named(m)));
    if (raw) own.raw = true;
    assert.deepEqual(neutral(cactuize(own, () => undefined as never)), want);
  });
}
