import type { Method } from "./settings.ts";

export interface HttpEntry {
  readonly kind: "http";
  readonly method: Method;
  readonly path: string;
}

/** An HTTP route of a function, below its name. */
export function http(method: Method, path = "/"): HttpEntry {
  return { kind: "http", method, path };
}
