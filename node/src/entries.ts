import type { Method } from "./settings.ts";

export interface HttpEntry {
  readonly kind: "http";
  readonly method: Method;
  readonly path: string;
}

export interface CronEntry {
  readonly kind: "cron";
  readonly schedule: string;
  readonly timezone?: string;
}

/** A queue starts a function, and can also get the result of one. */
export interface QueueEntry {
  readonly kind: "queue";
  readonly name: string;
}

export type Trigger = HttpEntry | CronEntry | QueueEntry;

/** Where the result of a Run goes: a queue, or a function of the project by its name. */
export type Destination = QueueEntry | string;

/** An HTTP route of a function, below its name. */
export function http(method: Method, path = "/"): HttpEntry {
  return { kind: "http", method, path };
}

/**
 * Runs the function on a schedule such as `0 3 * * *` or `@daily`, in UTC unless a time
 * zone such as `Europe/Paris` is given.
 */
export function cron(schedule: string, timezone?: string): CronEntry {
  return { kind: "cron", schedule, ...(timezone ? { timezone } : {}) };
}

/** Runs the function for what is put in a queue, see `cactus.enqueue`. Also a destination. */
export function queue(name: string): QueueEntry {
  return { kind: "queue", name };
}
