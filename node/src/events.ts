/**
 * One event of an event stream. Browsers hand `id` back in `Last-Event-ID` when they
 * reconnect, after `retry` milliseconds.
 */
export class ServerEvent {
  readonly data: unknown;
  readonly event?: string;
  readonly id?: string;
  readonly retry?: number;

  constructor(data: unknown, fields: { event?: string; id?: string; retry?: number } = {}) {
    this.data = data;
    this.event = fields.event;
    this.id = fields.id;
    this.retry = fields.retry;
  }

  encode(): string {
    let out = "";
    for (const name of ["event", "id", "retry"] as const) {
      const value = this[name];
      if (value === undefined) continue;
      if (/[\r\n\0]/.test(String(value))) throw new TypeError(`the ${name} of an event is a single line`);
      out += `${name}: ${value}\n`;
    }
    const data = typeof this.data === "string" ? this.data : JSON.stringify(this.data ?? null);
    for (const line of data.split(/\r\n|\r|\n/)) out += `data: ${line}\n`;
    return `${out}\n`;
  }
}

/**
 * An event stream (Server-Sent Events) of what `source` yields: a `ServerEvent`, text,
 * or any JSON value.
 *
 *     export const clock = cactuize({ timeout: "10m" }, () => events(ticks()));
 */
export function events(source: Iterable<unknown> | AsyncIterable<unknown>, init: ResponseInit = {}): Response {
  const items = Symbol.asyncIterator in source ? source[Symbol.asyncIterator]() : source[Symbol.iterator]();
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array<ArrayBuffer>>({
    async pull(controller) {
      const { done, value } = await items.next();
      if (done) controller.close();
      else controller.enqueue(encoder.encode((value instanceof ServerEvent ? value : new ServerEvent(value)).encode()));
    },
    async cancel() {
      await items.return?.();
    },
  });
  const headers = new Headers(init.headers);
  if (!headers.has("content-type")) headers.set("content-type", "text/event-stream");
  return new Response(body, { ...init, headers });
}
