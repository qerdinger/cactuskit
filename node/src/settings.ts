import type { HttpEntry } from "./entries.ts";
import type { AuthCheck, Middlewares } from "./middleware.ts";

export type Method = "ANY" | "GET" | "HEAD" | "POST" | "PUT" | "PATCH" | "DELETE" | "OPTIONS";

/**
 * The options of a function. The platform reads them without running your code, so
 * write the values out: `warm: 2`, not `warm: count`.
 */
export interface Options {
  /** The HTTP method. `GET` by default, every method for a raw function. */
  method?: Method;
  /** The path below the function's name, such as `/{id}`. `/` by default. */
  path?: string;
  /** Several routes, instead of `method` and `path`. */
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
  /** `isolated` by default, `full` for internet access. */
  network?: "isolated" | "full";
  /** A UUID that identifies the function whatever its name. */
  id?: string;
  /** The previous name of the function, so it keeps its history. */
  renamedFrom?: string;
  /** Allows the call or not. A refused call is a 401 and nothing else runs. */
  auth?: AuthCheck;
  /** What runs around the function: a chain, in which `parallel(...)` groups checks. */
  middlewares?: Middlewares;
}
