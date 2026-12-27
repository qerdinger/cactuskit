import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { cactuize, chain, cron, http, parallel, queue, webhook, type Context, type Middleware, type Options, type SocketEvent } from "../src/index.ts";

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

test("a group shares its options", () => {
  const [yes, no] = [() => true, () => false];
  const first: Middleware = (request, next) => next(request);
  const second: Middleware = (request, next) => next(request);
  const Admin = cactuize({ prefix: "admin", auth: yes, middlewares: [first] }, {
    list: cactuize({}, () => [1]),
    remove: cactuize({ auth: no, middlewares: [second] }, ({ id }: { id: string }) => id),
  });
  assert.equal(Admin.remove({ id: "7" }, {} as Context), "7");
  assert.deepEqual([declared(Admin.list).auth, declared(Admin.remove).auth], [yes, no]);
  assert.deepEqual([declared(Admin.list).middlewares, declared(Admin.remove).middlewares], [[first], [first, second]]);
  assert.throws(() => cactuize({ method: "GET" } as object, { list: cactuize({}, () => 1) }), /method is about one function/);
  assert.throws(() => cactuize({}, { helper: () => 1 }), /helper is not declared/);
  assert.throws(() => cactuize({ prefix: "a" } as Options, () => 1), /prefix is for a group/);
});

test("Runs and workflows exclude what is about requests", () => {
  const pass: Middleware = (request, next) => next(request);
  assert.throws(() => cactuize({ triggers: [cron("@daily")], middlewares: [pass] }, () => 1), /no request/);
  assert.throws(() => cactuize({ triggers: [queue("a")], raw: true }, () => new Response()), /no request/);
  assert.throws(() => cactuize({ retries: -1 }, () => 1), /retries/);
  for (const more of [{ auth: () => true }, { middlewares: [pass] }, { cache: "5m" }]) {
    assert.throws(() => cactuize({ workflow: true, ...more }, () => 1), /nobody waits/);
  }
  assert.throws(() => chain([]), /at least one/);
  assert.throws(() => chain([(() => 1) as never]), /names/);
  process.env.CACTUS_TARGET = "app.ts:fn";
  process.env.CACTUS_SHIM_FEATURES = "middlewares,auth";
  try {
    assert.throws(() => cactuize({ triggers: [cron("@daily")] }, () => 1), /does not run runs/);
    assert.throws(() => cactuize({ workflow: true }, () => 1), /does not run workflow/);
  } finally {
    delete process.env.CACTUS_TARGET;
    delete process.env.CACTUS_SHIM_FEATURES;
  }
});

const binding = (b: any) => {
  if (typeof b === "string") return { kind: "function", params: { name: b } };
  const { kind, method, ...params } = b;
  return { kind, params: { ...(method ? { method: method.toUpperCase() } : {}), ...params } };
};
const listed = (x: any) => (x === undefined || Array.isArray(x) ? x : [x]);

/** The neutral form of a declaration, as the platform's analyzer writes it. */
function neutral(fn: unknown) {
  const {
    method, path, triggers, raw, middlewares, handler, maxConcurrency, renamedFrom, memory, cpu, timeout, websocket,
    onSuccess, onError, workflow, replay, functions, ...same
  } = declared(fn);
  const first = raw ? "ANY" : workflow ? "POST" : "GET";
  const routes = websocket ? [{ kind: "websocket", path: path ?? "/" }] : triggers ?? [http(method ?? first, path ?? (raw ? "/{path...}" : "/"))];
  const out: Record<string, unknown> = { ...same };
  if (!functions) out.entries = routes.map(binding).map((b: any) => (raw ? { ...b, params: { ...b.params, request: "raw" } } : b));
  if (onSuccess) out.on_success = listed(onSuccess).map(binding);
  if (onError) out.on_error = listed(onError).map(binding);
  if (workflow) out.workflow = workflow === true ? { code: true } : workflow;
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
    const { options, raw, chain: isChain, class: ofClass, neutral: want } = JSON.parse(readFileSync(new URL(file, cases), "utf8"));
    const { max_concurrency, renamed_from, triggers, middlewares, on_success, on_error, steps, ...rest } = options;
    const named = (name: string): any => ({ [name]: () => undefined })[name];
    const made = (t: any): any => {
      if (Array.isArray(t)) return http(t[0], t[1]);
      if (t.cron) return cron(t.cron[0], t.cron[1]);
      if (t.webhook) return webhook(t.webhook[0], t.webhook[1], t.webhook[2]);
      return t.queue ? queue([t.queue].flat()[0]) : t.function;
    };
    const own: any = { ...rest };
    if (max_concurrency) own.maxConcurrency = max_concurrency;
    if (renamed_from) own.renamedFrom = renamed_from;
    if (triggers) own.triggers = triggers.map(made);
    if (on_success) own.onSuccess = on_success.map(made);
    if (on_error) own.onError = on_error.map(made);
    if (middlewares) own.middlewares = middlewares.map((m: any) => (Array.isArray(m) ? parallel(...m.map(named)) : named(m)));
    if (raw) own.raw = true;
    const it = isChain
      ? chain(steps.map((s: any) => (Array.isArray(s) ? parallel(...s) : s)), own)
      : cactuize(own, ofClass ? { one: cactuize({}, () => undefined) } : (() => undefined as never) as any);
    assert.deepEqual(neutral(it), want);
  });
}
