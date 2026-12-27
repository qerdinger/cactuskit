import { declaration } from "./declare.ts";
import type { Trigger } from "./entries.ts";
import type { Together } from "./middleware.ts";
import type { Options } from "./settings.ts";

export interface ChainOptions extends Pick<Options, "visibility" | "onSuccess" | "onError" | "id" | "renamedFrom"> {
  /** What starts it: `http`, `cron`, `queue` and `webhook`. */
  triggers?: readonly Trigger[];
  description?: string;
}

/** What `chain` returns. The platform goes through its steps, and nothing of it runs here. */
export interface Chain {
  readonly steps: readonly { name: string; call: string; after?: string[]; input?: unknown }[];
  readonly output: unknown;
}

/**
 * A workflow: functions of the project by their names, one after the other, whose progress is
 * saved. Export the result: its name is the workflow's name.
 *
 *     export const order = chain(["validate", "charge", parallel("sendEmail", "updateStock")], {
 *       triggers: [queue("orders")],
 *     });
 *
 * Every function gets the result of the one before. After `parallel` the next one gets an
 * object with the result of each, by name. A request gets the id of the Run right away:
 * `{"run": "..."}`.
 */
export function chain(functions: readonly (string | Together)[], options: ChainOptions = {}): Chain {
  if (!Array.isArray(functions) || functions.length === 0) throw new TypeError("a chain needs a list of at least one function");
  const steps: { name: string; call: string; after?: string[]; input?: unknown }[] = [];
  let before: string[] = [];
  let given: unknown;
  for (const member of functions as (string | Together)[]) {
    const together = typeof member !== "string";
    const group: string[] = [];
    for (const call of together ? (member?.members ?? [undefined]) : [member]) {
      if (typeof call !== "string" || !call) throw new TypeError("a chain takes the names of functions, and parallel(...) groups of names");
      const base = call.replace(/[^A-Za-z0-9_]/g, "_");
      let name = base;
      for (let n = 2; steps.some((s) => s.name === name); n++) name = `${base}_${n}`;
      group.push(name);
      steps.push({ name, call, ...(before.length ? { after: before, input: given } : {}) });
    }
    before = group;
    given = together ? Object.fromEntries(group.map((g) => [g, `\${steps.${g}}`])) : `\${steps.${group[0]}}`;
  }
  const made = { steps, output: given };
  Object.defineProperty(made, declaration, { value: Object.freeze({ ...options, workflow: made }) });
  return Object.freeze(made);
}

