/** Under this symbol the platform puts the pass of the current call. */
const pass = Symbol.for("cactus.pass");

/** Cactus, or the function that was called, answered with an error. */
export class CactusError extends Error {
  readonly status: number;
  readonly code: string;
  readonly invocation: string;

  constructor(status: number, code: string, message: string, invocation = "") {
    super(message);
    this.name = "CactusError";
    this.status = status;
    this.code = code;
    this.invocation = invocation;
  }
}

export interface RequestOptions {
  query?: Record<string, string>;
  json?: unknown;
  body?: string | Uint8Array<ArrayBuffer> | FormData;
  /** In milliseconds, 30000 by default. */
  timeout?: number;
}

/** Sends a request to the Cactus API and returns the JSON it answers. */
async function request<T = unknown>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const base = process.env.CACTUS_API;
  if (!base) throw new Error('this function cannot reach Cactus: declare it with network: "cactus"');
  if (!path.startsWith("/")) throw new TypeError(`the path must start with /: ${path}`); // it would change the host
  const headers: Record<string, string> = { accept: "application/json" };
  const token = (globalThis as Record<symbol, unknown>)[pass];
  if (typeof token === "string" && token) headers["x-cactus-token"] = token;
  if (options.json !== undefined) headers["content-type"] = "application/json";
  const query = options.query ? `?${new URLSearchParams(options.query)}` : "";
  const reply = await fetch(base.replace(/\/+$/, "") + path + query, {
    method,
    headers,
    body: options.json !== undefined ? JSON.stringify(options.json) : options.body,
    redirect: "manual", // following one could send the pass elsewhere
    signal: AbortSignal.timeout(options.timeout ?? 30_000),
  });
  const text = await reply.text();
  if (!reply.ok) {
    let error: { code?: string; message?: string } | string | undefined;
    try {
      error = JSON.parse(text)?.error;
    } catch {
      // not JSON
    }
    const { code = "error", message = "the request failed" } = typeof error === "string" ? { message: error } : (error ?? {});
    throw new CactusError(reply.status, code, message, reply.headers.get("x-cactus-invocation-id") ?? "");
  }
  return (text ? JSON.parse(text) : null) as T;
}

/**
 * Calls a function and returns its result. Its name is `project/environment/function`,
 * or only `function` in the same project and environment.
 */
async function call<T = unknown>(name: string, input: object = {}, options: { timeout?: number } = {}): Promise<T> {
  let parts = name.split("/");
  if (parts.length === 1) parts = ["-", "-", ...parts]; // the caller's own project and environment
  else if (parts.length === 5) parts.splice(1, 0, "preview");
  if (![3, 6].includes(parts.length) || parts.includes("")) {
    throw new TypeError(`a function is named project/environment/function, not ${name}`);
  }
  return request("POST", `/call/${parts.map(encodeURIComponent).join("/")}`, { json: input, timeout: options.timeout });
}

/**
 * Calls other functions, and Cactus itself. The function needs `network: "cactus"`.
 *
 *     await cactus.call("text-tools/prod/count", { text: "hello" });
 *
 * Cactus knows which function calls, and for which user, from the pass it hands over
 * with each call. The pass is sent to Cactus and nowhere else.
 */
export const cactus = Object.freeze({ call, request });
