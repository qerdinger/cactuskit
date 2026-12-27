import type { Context } from "./middleware.ts";
import type { Options } from "./settings.ts";
import type { SocketHandler, StatefulHandler } from "./sockets.ts";

/** Under this symbol the platform finds what a function declares. */
const declaration = Symbol.for("cactus.declaration");

export type Handler<Input, Output> = (input: Input, context: Context) => Output;
export type RawHandler = (request: Request, context: Context) => Response | Promise<Response>;

/**
 * Declares a function that takes the HTTP request itself. It serves every method
 * and path below its name, unless the options say otherwise.
 */
export function cactuize(options: Options & { raw: true }, handler: RawHandler): RawHandler;
/**
 * Declares a WebSocket whose connections have an instance each:
 *
 *     export const chat = cactuize({ websocket: true, stateful: true, timeout: "1h" }, async (socket) => {
 *       for await (const message of socket) socket.send(message);
 *     });
 */
export function cactuize(options: Options & { websocket: true; stateful: true }, handler: StatefulHandler): StatefulHandler;
/**
 * Declares a WebSocket. Every message is a call, and `session` lasts between them:
 *
 *     export const chat = cactuize({ websocket: true }, ({ type, message, session }) => {
 *       if (type === "message") return `${(session.count = (session.count ?? 0) + 1)}: ${message}`;
 *     });
 */
export function cactuize<Session extends object = Record<string, any>>(
  options: Options & { websocket: true; stateful?: false },
  handler: SocketHandler<Session>,
): SocketHandler<Session>;
/**
 * Declares a function. Export the result: its name is the function's name.
 *
 *     export const hello = cactuize({ method: "GET" }, ({ name }: { name: string }) => ({ hello: name }));
 *
 * It returns any JSON value, or a `Response` to choose the status.
 */
export function cactuize<Input = Record<string, unknown>, Output = unknown>(
  options: Options & { raw?: false; websocket?: false; stateful?: false },
  handler: Handler<Input, Output>,
): Handler<Input, Output>;
export function cactuize(options: Options & { raw?: boolean; websocket?: boolean; stateful?: boolean }, handler: (...args: any[]) => unknown): any {
  if (typeof options !== "object" || options === null || typeof handler !== "function") {
    throw new TypeError("cactuize takes its options and a function: cactuize({}, () => ...)");
  }
  if (options.stateful && !options.websocket) throw new TypeError("stateful is for WebSockets: add websocket: true");
  if (options.triggers && options.entries) throw new TypeError("entries is the former name of triggers: use only triggers");
  if (options.websocket) {
    if (options.raw || options.method || options.triggers || options.entries) throw new TypeError("a WebSocket function has a path, and no method, triggers or raw");
    if (options.middlewares?.length) throw new TypeError("middlewares run around requests; a WebSocket function has none");
  }
  const features = { middlewares: options.middlewares?.length, auth: options.auth, websocket: options.websocket };
  for (const [feature, used] of Object.entries(features)) {
    if (used) requireShim(feature);
  }
  // A new function each time, so one handler can be declared twice.
  const declared = (...args: unknown[]) => handler(...args);
  Object.defineProperty(declared, declaration, { value: Object.freeze({ ...options, handler }) });
  return declared;
}

/** Refuses to load on a platform that would silently skip a check. */
function requireShim(feature: string) {
  const env = process.env;
  if (env.CACTUS_TARGET !== undefined && !(env.CACTUS_SHIM_FEATURES ?? "").split(",").includes(feature)) {
    throw new Error(`this Cactus platform does not run ${feature}; upgrade it`);
  }
}
