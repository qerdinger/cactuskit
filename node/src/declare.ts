import type { Context } from "./middleware.ts";
import type { Options } from "./settings.ts";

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
 * Declares a function. Export the result: its name is the function's name.
 *
 *     export const hello = cactuize({ method: "GET" }, ({ name }: { name: string }) => ({ hello: name }));
 *
 * It returns any JSON value, or a `Response` to choose the status.
 */
export function cactuize<Input = Record<string, unknown>, Output = unknown>(
  options: Options & { raw?: false },
  handler: Handler<Input, Output>,
): Handler<Input, Output>;
export function cactuize(options: Options & { raw?: boolean }, handler: (...args: any[]) => unknown): any {
  if (typeof options !== "object" || options === null || typeof handler !== "function") {
    throw new TypeError("cactuize takes its options and a function: cactuize({}, () => ...)");
  }
  for (const [feature, used] of [["middlewares", options.middlewares?.length], ["auth", options.auth]] as const) {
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
