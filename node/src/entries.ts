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

/** How a service signs what it sends. `standard` is https://www.standardwebhooks.com. */
export type WebhookProvider = "github" | "stripe" | "standard";

export interface WebhookEntry {
  readonly kind: "webhook";
  readonly provider: WebhookProvider;
  readonly secret: string;
  readonly path: string;
}

/** What a function gets from a webhook. */
export interface Webhook<T = unknown> {
  /** The body that was sent. */
  payload: T;
  /** The type of the event, such as `push` or `invoice.paid`. */
  event: string;
  /** The id of the delivery, the same when it is sent again. */
  delivery: string;
}

export type Trigger = HttpEntry | CronEntry | QueueEntry | WebhookEntry;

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

/**
 * Runs the function for what another service sends to `POST path`, below the function's name, once
 * its signature is checked. `secret` is the name of the environment variable that has the secret,
 * not the secret itself. The function gets a `Webhook`.
 */
export function webhook(provider: WebhookProvider, secret: string, path = "/"): WebhookEntry {
  return { kind: "webhook", provider, secret, path };
}

/** Runs the function for what is put in a queue, see `cactus.enqueue`. Also a destination. */
export function queue(name: string): QueueEntry {
  return { kind: "queue", name };
}
