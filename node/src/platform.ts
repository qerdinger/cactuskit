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
 * Puts work in a queue of the caller's own project and environment, and returns the id of
 * the Run. It begins after `delay` seconds. The function behind the queue acts for the
 * function that calls this, not for its user.
 */
async function enqueue(queue: string, input: object = {}, options: { delay?: number } = {}): Promise<string> {
  const { id } = await request<{ id: string }>("POST", "/runs", { json: { queue, input, delay: options.delay ?? 0 } });
  return id;
}

/**
 * Sends an event to the Run of a workflow of the caller's own project and environment. The
 * step that waits for it, now or later, gets `data` as its result.
 */
async function sendEvent(run: string, event: string, data: unknown = null): Promise<void> {
  await request("POST", `/runs/${encodeURIComponent(run)}/events/${encodeURIComponent(event)}`, { json: data });
}

/** An open WebSocket. */
export interface Connection {
  readonly id: string;
  readonly function: string;
}

/** The open WebSockets of the caller's own project and environment, of one function if it is named. */
async function connections(name?: string): Promise<Connection[]> {
  const found = await request<{ connections: Connection[] }>("GET", "/connections", { query: name ? { function: name } : undefined });
  return found.connections;
}

/**
 * Sends a message on a WebSocket: text and bytes as they are, other values as JSON.
 * A connection that is gone is a `CactusError` with status 404.
 */
async function send(connection: string, message: unknown): Promise<void> {
  const json =
    message instanceof Uint8Array
      ? { data: Buffer.from(message.buffer, message.byteOffset, message.byteLength).toString("base64") }
      : { text: typeof message === "string" ? message : JSON.stringify(message) };
  await request("POST", `/connections/${encodeURIComponent(connection)}`, { json });
}

/** Closes a WebSocket. */
async function disconnect(connection: string, code = 1000, reason = ""): Promise<void> {
  await request("DELETE", `/connections/${encodeURIComponent(connection)}`, { query: { code: String(code), reason } });
}

/**
 * Calls other functions, and Cactus itself. The function needs `network: "cactus"`.
 *
 *     await cactus.call("text-tools/prod/count", { text: "hello" });
 *
 * `cactus.enqueue` puts work in a queue, and `cactus.sendEvent` tells a workflow something.
 * It also reaches open WebSockets: `cactus.connections`, `cactus.send` and
 * `cactus.disconnect`.
 *
 * Cactus knows which function calls, and for which user, from the pass it hands over
 * with each call. The pass is sent to Cactus and nowhere else.
 */
export const cactus = Object.freeze({ call, request, enqueue, sendEvent, connections, send, disconnect });
