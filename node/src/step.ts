/**
 * The steps of a workflow that is written as a function.
 *
 * The function stops at a step whose result is not there yet, and its instance is free.
 * Later it runs again from the top, and gets the results so far right away. So it must ask
 * for the same steps every time.
 */

/** Such as `90s`, `2h` or `3d`. */
export type Duration = `${number}${"ms" | "s" | "m" | "h" | "d"}`;

const UNITS: Record<string, number> = { ms: 0.001, s: 1, m: 60, h: 3600, d: 86_400 };
const LONGEST = 10 * 366 * 86_400;

/** A step finally failed. `code` says how, such as `handler_error` or `wait_timeout`. */
export class StepError extends Error {
  readonly step: string;
  readonly code: string;

  constructor(step: string, code: string, message: string) {
    super(`step ${step}: ${message || code}`);
    this.name = "StepError";
    this.step = step;
    this.code = code;
  }
}

/** What became of a step, as the platform tells it. */
export interface Known {
  name: string;
  kind: string;
  target?: string;
  state: string;
  result?: unknown;
  error?: { code?: string; message?: string };
}

interface Asked {
  name: string;
  kind: string;
  target: string;
  input?: unknown;
  retries?: number;
  timeout?: number;
}

/** The fields of a reply that ends one run of the function, or what it returned. */
export type Outcome =
  | { suspended: true; steps: Asked[] }
  | { final: true; error: { code: string; message: string } }
  | { result: unknown };

/** Why the function cannot go on. */
class Mismatch extends Error {}

const never = new Promise<never>(() => {});

/** How long code that also waits for something else may take to ask for its former steps again. */
const PATIENCE = 2000;

/** One run of the function: what it got before, and what it asks for now. */
class Flow {
  readonly history: Map<string, Known>;
  readonly asked: string[] = [];
  readonly seen = new Set<string>();
  readonly fresh: Asked[] = [];
  over = false;
  /** Ends the wait for the function: with a mismatch, or when it needs a result that is not there. */
  stop!: (mismatch?: Mismatch) => void;
  readonly stopped: Promise<Mismatch | undefined>;

  constructor(history: readonly Known[]) {
    this.history = new Map(history.map((s) => [s.name, s]));
    this.stopped = new Promise((done) => {
      this.stop = done;
    });
  }

  ask<T>(kind: string, target: string, given: string | undefined, more: Partial<Asked>): Step<T> {
    if (this.over) return new Step(this, ""); // nothing is asked for any more, and it never ends
    const base = given || target.replace(/[^A-Za-z0-9_]/g, "_") || kind;
    let name = base;
    for (let n = 2; this.asked.includes(name); n++) name = `${base}_${n}`;
    this.asked.push(name);
    const before = this.history.get(name);
    if (!before) this.fresh.push({ name, kind, target, ...more });
    else if (before.kind !== kind || (before.target ?? "") !== target) {
      const say = (...words: string[]) => words.filter(Boolean).join(" ");
      this.over = true;
      this.stop(new Mismatch(`step ${name} was ${say(before.kind, before.target ?? "")}, and is ${say(kind, target)} now`));
    }
    return new Step(this, name);
  }

  pending(name: string): boolean {
    const state = this.history.get(name)?.state;
    return state === undefined || state === "running";
  }

  /** The result of a step that has ended. */
  result(name: string): unknown {
    const known = this.history.get(name)!;
    if (known.state !== "succeeded") throw new StepError(name, known.error?.code || known.state, known.error?.message ?? "");
    // A copy: changing it must not change the next one.
    return known.result === undefined ? null : structuredClone(known.result);
  }

  get missing(): string | undefined {
    return [...this.history.keys()].find((name) => !this.asked.includes(name));
  }
}

/**
 * A step that has begun. `await` it for its result; a `StepError` says that it finally
 * failed. The workflow ends after all of its steps, also those that nobody awaits.
 */
export class Step<T> implements Promise<T> {
  readonly name: string;
  readonly #flow: Flow;

  /** @internal */
  constructor(flow: Flow, name: string) {
    this.#flow = flow;
    this.name = name;
  }

  // Not a real Promise underneath: a failure that nobody looks at is not an unhandled
  // rejection, and the first look at a step that still runs is what stops the function.
  #settle(): Promise<T> {
    const flow = this.#flow;
    if (flow.over) return never;
    flow.seen.add(this.name);
    if (flow.pending(this.name)) {
      // Other branches of the function first get their turn to ask for steps.
      setImmediate(() => flow.stop());
      return never;
    }
    try {
      return Promise.resolve(flow.result(this.name) as T);
    } catch (e) {
      return Promise.reject(e);
    }
  }

  then<A = T, B = never>(done?: ((value: T) => A | PromiseLike<A>) | null, failed?: ((reason: any) => B | PromiseLike<B>) | null): Promise<A | B> {
    return this.#settle().then(done, failed);
  }

  catch<B = never>(failed?: ((reason: any) => B | PromiseLike<B>) | null): Promise<T | B> {
    return this.#settle().catch(failed);
  }

  finally(done?: (() => void) | null): Promise<T> {
    return this.#settle().finally(done);
  }

  get [Symbol.toStringTag](): string {
    return "Step";
  }
}

let current: Flow | null = null;

function flow(): Flow {
  if (!current) throw new Error("steps are for a function with workflow: true, while the platform runs it");
  return current;
}

function seconds(duration: Duration): number {
  const [, amount, unit] = /^(\d+(?:\.\d+)?)(ms|s|m|h|d)$/.exec(duration) ?? [];
  const s = Number(amount) * UNITS[unit ?? ""]!;
  if (!(s > 0 && s < LONGEST)) throw new TypeError(`${JSON.stringify(duration)} is not a duration such as "90s", "2h" or "3d", ten years at most`);
  return s;
}

/**
 * Calls a function of the project, by its name. The step begins at once, so several run at
 * the same time with `Promise.all`:
 *
 *     const [a, b] = await Promise.all([step.call("resize", { size: 1 }), step.call("resize", { size: 2 })]);
 *
 * `retries` is how often to try again after an error, by default what the function says.
 * `name` is that of the step, by default the function's, with a number when it comes again.
 */
function call<T = any>(name: string, input: object = {}, options: { retries?: number; name?: string } = {}): Step<T> {
  if (typeof name !== "string" || !name) throw new TypeError("a step calls a function by its name");
  if (typeof input !== "object" || input === null || Array.isArray(input)) throw new TypeError("the input of a step is an object");
  checkRetries(options.retries);
  return flow().ask("call", name, options.name, {
    input: JSON.parse(JSON.stringify(input)), // as it is now, and not when the function stops
    ...(options.retries === undefined ? {} : { retries: options.retries }),
  });
}

/**
 * Waits for an event that someone sends to this Run, and returns its data. Without one after
 * `timeout` it is a `StepError` with the code `wait_timeout`.
 */
function waitFor<T = any>(event: string, options: { timeout?: Duration; name?: string } = {}): Step<T> {
  if (typeof event !== "string" || !/^[A-Za-z0-9_.-]{1,64}$/.test(event)) {
    throw new TypeError("the name of an event has letters, digits, _, - and ., 64 at most");
  }
  return flow().ask("wait", event, options.name, options.timeout === undefined ? {} : { timeout: seconds(options.timeout) });
}

/** Waits without an instance, for as long as `12h` says. */
function sleep(duration: Duration, options: { name?: string } = {}): Step<null> {
  return flow().ask("sleep", "", options.name, { timeout: seconds(duration) });
}

/**
 * The steps of a workflow: a function with `workflow: true`.
 *
 *     export const order = cactuize({ workflow: true }, async ({ id }: { id: string }) => {
 *       const payment = await step.call("charge", { id }, { retries: 3 });
 *       await step.waitFor("approval", { timeout: "3d" });
 *       return step.call("ship", { payment: payment.id });
 *     });
 *
 * The function runs again from the top after every wait, and gets the results so far. Put
 * anything random, the time, and everything with an effect into functions that it calls.
 */
export const step = Object.freeze({ call, waitFor, sleep });

export function checkRetries(retries: number | undefined): void {
  if (retries !== undefined && (!Number.isInteger(retries) || retries < 0)) throw new TypeError("retries is how often to try again: 0 or more");
}

/**
 * What the platform's shim calls, which finds it in the declaration. `run` calls the function.
 * Whatever is no step's failure is thrown as it is.
 */
export async function replay(history: readonly Known[], run: () => unknown): Promise<Outcome> {
  const now = (current = new Flow(history));
  const suspended = Symbol("suspended");
  try {
    const work = (async () => {
      const result = await run();
      for (const name of now.asked) {
        if (now.pending(name)) return suspended; // the workflow ends after all of its steps
        if (!now.seen.has(name)) now.result(name); // nobody looked at a failure: the end does
      }
      return { result };
    })();
    let ended = await Promise.race([work, now.stopped.then((mismatch) => mismatch ?? suspended)]);
    if (ended instanceof Mismatch) return changed(ended.message);
    if (now.missing !== undefined && ended === suspended) {
      // It may still wait for something that is no step.
      const late = Date.now() + PATIENCE;
      while (now.missing !== undefined && !now.over && Date.now() < late) await new Promise((next) => setTimeout(next, 5));
    }
    if (now.missing !== undefined) return changed(`it asked for step ${now.missing} before, and not this time`);
    if (now.over) return changed((await now.stopped)?.message ?? "it asked for another step");
    if (ended === suspended) return { suspended: true, steps: now.fresh };
    return ended as { result: unknown };
  } catch (e) {
    if (e instanceof StepError) return { final: true, error: { code: e.code, message: e.message } };
    throw e;
  } finally {
    now.over = true;
    current = null;
  }
}

function changed(how: string): Outcome {
  return {
    final: true,
    error: {
      code: "replay_mismatch",
      message: `the workflow took another way than before: ${how}. It must ask for the same steps every time it runs`,
    },
  };
}
