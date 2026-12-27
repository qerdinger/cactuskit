import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { cactuize, step, StepError, type Context } from "../src/index.ts";

const declaration = Symbol.for("cactus.declaration");

// The functions of contract/replays, in the language's own way.
const functions: Record<string, (input: any) => unknown> = {
  async order({ id }) {
    const p = await step.call("charge", { id }, { retries: 3 });
    await step.waitFor("approval", { timeout: "3d" });
    try {
      await step.call("ship", { payment: p.id });
    } catch (e) {
      if (!(e instanceof StepError)) throw e;
      await step.call("refund", { why: e.code });
    }
    return p.id;
  },
  async together() {
    const [a, b] = [step.call("resize", { n: 1 }), step.call("resize", { n: 2 })];
    await step.sleep("1h");
    return [await a, await b];
  },
  forgotten() {
    step.call("audit");
    return "ok";
  },
  async stubborn() {
    try {
      await step.call("a");
    } catch {
      // whatever it is
    }
    return "done";
  },
  async changed() {
    await step.call("b");
    return "done";
  },
};

/** One round, answered as the shim does. */
async function round(fn: (input: any) => unknown, steps: object[], input: object = {}): Promise<any> {
  const { replay, handler } = (cactuize({ workflow: true }, fn) as any)[declaration];
  const out = await replay(steps, () => handler(input, {} as Context));
  if (out.suspended) return out;
  if (out.final) return { status: 500, ...out };
  return { status: 200, payload: out.result ?? null };
}

const done = (name: string, result: unknown = null, target = name) => ({ name, kind: "call", target, state: "succeeded", result });

const cases = JSON.parse(readFileSync(new URL("../../contract/replays/cases.json", import.meta.url), "utf8"));
for (const { name, rounds } of cases) {
  test(`replay: ${name}`, { timeout: 20_000 }, async () => {
    for (const [i, { steps, reply }] of rounds.entries()) {
      const got = await round(functions[name]!, steps, { id: "o1" });
      if (reply.error?.code === "replay_mismatch") delete got.error.message;
      assert.deepEqual(Object.fromEntries(Object.keys(reply).map((k) => [k, got[k]])), reply, `round ${i}`);
    }
  });
}

test("several steps at the same time", async () => {
  const all = () => Promise.all([1, 2].map((n) => step.call("a", { n })));
  assert.equal((await round(all, [])).steps.length, 2);
  assert.deepEqual((await round(all, [done("a", 1), done("a_2", 2, "a")])).payload, [1, 2]);
  // A branch goes on while another one waits.
  const branches = () => Promise.all([step.call("slow"), step.call("a").then(() => step.call("b"))]);
  assert.deepEqual((await round(branches, [{ ...done("slow"), state: "running" }, done("a")])).steps.map((s: any) => s.name), ["b"]);
});

test("a step that is asked for late is not a change", async () => {
  const late = async () => {
    const later = new Promise((next) => setTimeout(next, 50)).then(() => step.call("b"));
    return Promise.all([step.call("a"), later]);
  };
  const running = (name: string) => ({ ...done(name), state: "running" });
  assert.deepEqual(await round(late, [running("a"), running("b")]), { suspended: true, steps: [] });
});

test("nothing goes on after a stop", async () => {
  const cleans = async () => {
    try {
      await step.call("a");
    } finally {
      await step.call("z");
    }
  };
  assert.deepEqual((await round(cleans, [])).steps.map((s: any) => s.name), ["a"]);
  assert.deepEqual((await round(cleans, [done("a")])).steps.map((s: any) => s.name), ["z"]);
});

test("a failure that is looked at later is no accident", async () => {
  const failed = { name: "a", kind: "call", target: "a", state: "failed", error: { code: "x", message: "y" } };
  const later = async () => {
    const a = step.call("a");
    await step.sleep("1s");
    return a.catch((e) => e.code);
  };
  assert.equal((await round(later, [failed])).suspended, true);
  assert.equal((await round(later, [failed, { name: "sleep", kind: "sleep", state: "succeeded" }])).payload, "x");
});

test("other errors are not final", async () => {
  const broken = async () => {
    await step.call("a");
    throw new RangeError("x");
  };
  assert.equal((await round(broken, [])).suspended, true);
  await assert.rejects(round(broken, [done("a")]), RangeError);
});

test("results are copies", async () => {
  const changes = async () => {
    const a = step.call("a");
    (await a).x = 1;
    return a;
  };
  assert.deepEqual((await round(changes, [done("a", {})])).payload, {});
});

test("wrong steps fail at once", async () => {
  assert.throws(() => step.call("a"), /workflow: true/);
  for (const bad of [() => step.call(5 as never), () => step.call("a", [] as never), () => step.call("a", {}, { retries: -1 }),
    () => step.waitFor("a b"), () => step.sleep("soon" as never), () => step.sleep("0s"), () => step.sleep(5 as never)]) {
    await assert.rejects(round(bad, []), TypeError);
  }
});

test("names of steps", async () => {
  const names = () => {
    step.call("Shop.charge");
    step.call("fn", {}, { name: "mine" });
  };
  assert.deepEqual((await round(names, [])).steps.map((s: any) => [s.name, s.target]), [["Shop_charge", "Shop.charge"], ["mine", "fn"]]);
});
