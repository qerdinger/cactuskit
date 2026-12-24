import assert from "node:assert/strict";
import { test } from "node:test";

import { events, ServerEvent } from "../src/index.ts";

test("events are encoded", async () => {
  assert.equal(new ServerEvent("a\nb\r\nc").encode(), "data: a\ndata: b\ndata: c\n\n");
  assert.equal(new ServerEvent({ n: 1 }, { event: "tick", id: "7", retry: 100 }).encode(), 'event: tick\nid: 7\nretry: 100\ndata: {"n":1}\n\n');
  assert.throws(() => new ServerEvent("x", { event: "a\ndata: forged" }).encode(), TypeError);
});

test("events come from any iterator", async () => {
  async function* ticks() {
    yield { n: 0 };
    yield "text";
  }
  const response = events(ticks(), { status: 201, headers: { "x-a": "b" } });
  assert.deepEqual([response.status, response.headers.get("content-type"), response.headers.get("x-a")], [201, "text/event-stream", "b"]);
  assert.equal(await response.text(), 'data: {"n":0}\n\ndata: text\n\n');
  assert.equal(await events([1]).text(), "data: 1\n\n");
});
