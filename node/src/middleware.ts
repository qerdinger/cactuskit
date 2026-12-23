/** What a call knows besides its input. */
export interface Context {
  /** The id of the call, as in the logs. */
  readonly id: string;
  /** The path parameters. */
  readonly params: Readonly<Record<string, string>>;
  /**
   * The HTTP request. For functions with decoded input its body is that input as
   * JSON, except for GET and HEAD, which have none.
   */
  readonly request: Request;
  /** Values that middlewares leave for the function. */
  readonly state: Record<string, unknown>;
}

type Awaitable<T> = T | Promise<T>;

export type AuthCheck = (request: Request, context: Context) => Awaitable<boolean>;

/** Runs the rest of the chain and the function. */
export type Next = (request: Request) => Promise<Response>;

/** Returns `next(request)`, or its own response to answer early. */
export type Middleware = (request: Request, next: Next, context: Context) => Awaitable<Response>;

/**
 * An independent check. A `Response` refuses the call; any other value is kept in
 * `context.state` under the check's name.
 */
export type Check = (request: Request, context: Context) => unknown;

/** Checks that run at the same time. */
export interface Parallel {
  readonly members: readonly Check[];
}

export type Middlewares = readonly (Middleware | Parallel)[];

/** Groups checks that do not depend on each other, so they run at the same time. */
export function parallel(...members: Check[]): Parallel {
  if (members.length === 0) throw new TypeError("parallel() needs at least one check");
  const names = new Set<string>();
  for (const member of members) {
    if (typeof member !== "function") throw new TypeError("parallel() takes functions");
    if (!member.name) throw new TypeError("parallel() needs named functions: their name is the key in context.state");
    if (names.has(member.name)) throw new TypeError(`parallel() has several checks named ${member.name}`);
    names.add(member.name);
  }
  return { members };
}
