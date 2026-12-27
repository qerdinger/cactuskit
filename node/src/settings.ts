import type { Destination, HttpEntry, Trigger } from "./entries.ts";
import type { AuthCheck, Middlewares } from "./middleware.ts";

export type Method = "ANY" | "GET" | "HEAD" | "POST" | "PUT" | "PATCH" | "DELETE" | "OPTIONS";

export type Attribute = string | number | boolean | readonly string[] | Attributes;
/** Nested, dotted or mixed keys: `{ "a.b": 1 }` is `{ a: { b: 1 } }`. */
export interface Attributes {
  readonly [name: string]: Attribute;
}

/**
 * The options of a function. The platform reads them without running your code, so
 * write the values out: `warm: 2`, not `warm: count`.
 */
export interface Options {
  /** The HTTP method. `GET` by default, every method for a raw function. */
  method?: Method;
  /** The path below the function's name, such as `/{id}`. `/` by default. */
  path?: string;
  /**
   * What starts the function, instead of `method` and `path`: `http`, `cron`, `queue` and `webhook`.
   * Without `http` nobody but the project's own functions may call it, unless `visibility`
   * says otherwise.
   */
  triggers?: readonly Trigger[];
  /** @deprecated The former name of `triggers`. */
  entries?: readonly HttpEntry[];
  /** Memory limit, such as `128Mi`. */
  memory?: string;
  /** CPU limit, such as `500m`. */
  cpu?: string;
  /** Time limit of a call, cold start included, such as `5s`. `30s` by default. */
  timeout?: string;
  /** Calls served at the same time. More get a 429. */
  maxConcurrency?: number;
  /** Instances kept alive per environment, 16 at most. */
  warm?: number;
  /** `isolated` by default, `cactus` to call other functions and Cactus itself, `full` for internet access as well. */
  network?: "isolated" | "cactus" | "full";
  /**
   * Who may call the function: `public` (the default), `project`, `private`, a pattern
   * of functions such as `shop/prod/*`, or a list.
   */
  visibility?: string | readonly string[];
  /** What the function may do on Cactus, such as `cactus.v1.project.list@*`. */
  scopes?: string | readonly string[];
  /** Marks for other projects, which Cactus does not interpret. */
  attributes?: Attributes;
  /**
   * How long a reply to a `GET` is given again, such as `5m`. It is the same for every
   * caller: the function only gets the headers named in `vary`.
   */
  cache?: string;
  /** The request headers that a cached reply depends on, such as `accept-language`. */
  vary?: string | readonly string[];
  /** A UUID that identifies the function whatever its name. */
  id?: string;
  /** The previous name of the function, so it keeps its history. */
  renamedFrom?: string;
  /**
   * How often a Run is tried again after an error: 3 times by default for a queue or a webhook, never
   * otherwise. The waits grow from 10 seconds to an hour.
   */
  retries?: number;
  /** Queues and functions that get the result of a Run. */
  onSuccess?: Destination | readonly Destination[];
  /** Queues and functions that hear about a Run that finally failed. */
  onError?: Destination | readonly Destination[];
  /** The function is a workflow: it asks for steps with `step`, and always works for a Run. */
  workflow?: boolean;
  /** Allows the call or not. A refused call is a 401 and nothing else runs. */
  auth?: AuthCheck;
  /** What runs around the function: a chain, in which `parallel(...)` groups checks. */
  middlewares?: Middlewares;
}

/**
 * The options of a group of functions. Each is a default, and what a function says itself
 * wins. The middlewares of the group run first, and attributes are merged.
 */
export interface GroupOptions
  extends Pick<
    Options,
    | "visibility" | "scopes" | "auth" | "middlewares" | "attributes" | "network" | "warm"
    | "memory" | "cpu" | "timeout" | "maxConcurrency" | "retries" | "onSuccess" | "onError"
  > {
  /** Where the functions are served: `/<prefix>/<function>`. The group's name in lower case by default. */
  prefix?: string;
}
