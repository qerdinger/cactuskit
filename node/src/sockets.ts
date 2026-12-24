import type { Context } from "./middleware.ts";

/** Text, or the bytes of a binary message. */
export type Message = string | Uint8Array;

/**
 * What happened on a connection. What the function returns is sent to the client:
 * text and bytes as they are, other values as JSON, nothing for `undefined`. At
 * connect it may return a `Response` with a status of 400 or more, which refuses the
 * connection.
 */
export interface SocketEvent<Session extends object = Record<string, any>> {
  readonly type: "connect" | "message" | "disconnect";
  readonly connection: string;
  /** Set when `type` is `message`. */
  readonly message?: Message;
  /**
   * What the connection remembers: any JSON object, empty at first. It is kept when
   * the call succeeds, until the client leaves.
   */
  session: Session;
  /** Of the client's request, at connect only. */
  readonly query: Readonly<Record<string, string>>;
  readonly headers: Headers;
  /** The message, decoded. */
  json<T = any>(): T;
  /** Ends the connection, after what the function returns was sent. */
  close(code?: number, reason?: string): void;
}

/**
 * The connection of a stateful function. The client is only accepted at the first
 * `accept`, `send` or `receive`: until then the function can return a `Response` with a
 * status of 400 or more instead. A loop over the socket ends when the client leaves.
 */
export interface Socket extends AsyncIterable<Message> {
  readonly connection: string;
  readonly query: Readonly<Record<string, string>>;
  readonly headers: Headers;
  /** How the connection ended, undefined while it is open. */
  readonly closed?: { readonly code: number; readonly reason: string };
  accept(): void;
  /** Sends text and bytes as they are, other values as JSON. */
  send(message: unknown): void;
  /** Waits for a message. `undefined` when the client left. */
  receive(): Promise<Message | undefined>;
  /** Ends the connection when the function returns. Nothing is received any more. */
  close(code?: number, reason?: string): void;
}

/** Serves a WebSocket: connect, every message and disconnect are calls of their own. */
export type SocketHandler<Session extends object = Record<string, any>> = (event: SocketEvent<Session>, context: Context) => unknown;

/** Serves one connection from its beginning to its end, in an instance of its own. */
export type StatefulHandler = (socket: Socket, context: Context) => unknown;
