import assert from "node:assert/strict";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { after, before, test } from "node:test";

import { cactus, CactusError } from "../src/index.ts";

const seen: unknown[] = [];
const server = createServer(async (request, response) => {
  let body = "";
  for await (const chunk of request) body += chunk;
  seen.push([request.url, request.headers["x-cactus-token"], body]);
  if (request.url === "/away") return response.writeHead(302, { location: "/elsewhere" }).end();
  if (request.url?.startsWith("/connections?")) return response.end('{"connections":[{"id":"c1","function":"chat"}]}');
  if (request.url?.startsWith("/connections/")) return response.writeHead(204).end();
  if (request.url?.endsWith("/broken")) {
    response.writeHead(404, { "x-cactus-invocation-id": "7" });
    return response.end('{"error":{"code":"route_not_found","message":"no such route"}}');
  }
  response.end('{"n":3}');
});

before(async () => {
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  process.env.CACTUS_API = `http://127.0.0.1:${(server.address() as AddressInfo).port}/`;
  (globalThis as any)[Symbol.for("cactus.pass")] = "cactp_x";
});
after(() => server.close());

test("functions are called by their name", async () => {
  for (const [name, path] of [
    ["my shop/prod/Orders.create", "/call/my%20shop/prod/Orders.create"],
    ["count", "/call/-/-/count"],
    ["shop/acme/shop/12/count", "/call/shop/preview/acme/shop/12/count"],
  ]) {
    assert.deepEqual(await cactus.call(name!, { a: "b" }), { n: 3 });
    assert.deepEqual(seen.pop(), [path, "cactp_x", '{"a":"b"}']);
  }
  for (const name of ["", "a/b", "a//b", "a/b/c/d"]) await assert.rejects(cactus.call(name), TypeError);
});

test("open WebSockets are reached by their id", async () => {
  assert.deepEqual(await cactus.connections("chat"), [{ id: "c1", function: "chat" }]);
  assert.equal((seen.pop() as string[])[0], "/connections?function=chat");
  for (const [message, body] of [["hi", '{"text":"hi"}'], [{ a: 1 }, '{"text":"{\\"a\\":1}"}'], [new Uint8Array([0, 255]), '{"data":"AP8="}']]) {
    await cactus.send("c1", message);
    assert.deepEqual(seen.pop(), ["/connections/c1", "cactp_x", body]);
  }
  await cactus.disconnect("c1", 4001, "a b");
  assert.equal((seen.pop() as string[])[0], "/connections/c1?code=4001&reason=a+b");
});

test("work goes in queues, and events to workflows", async () => {
  await cactus.enqueue("mail", { to: "ada" }, { delay: 5 });
  assert.deepEqual(seen.pop(), ["/runs", "cactp_x", '{"queue":"mail","input":{"to":"ada"},"delay":5}']);
  await cactus.sendEvent("r/1", "approval", true);
  assert.deepEqual(seen.pop(), ["/runs/r%2F1/events/approval", "cactp_x", "true"]);
  await cactus.sendEvent("r1", "approval");
  assert.equal((seen.pop() as string[])[2], "null");
});

test("errors have a status and a code", async () => {
  await assert.rejects(cactus.call("shop/prod/broken"), (e: unknown) => {
    assert.ok(e instanceof CactusError);
    assert.deepEqual([e.status, e.code, e.invocation], [404, "route_not_found", "7"]);
    return true;
  });
});

test("the pass only goes to Cactus", async () => {
  seen.length = 0;
  await assert.rejects(cactus.request("GET", "/away"), { status: 302 });
  assert.equal(seen.length, 1);
  await assert.rejects(cactus.request("GET", "@elsewhere/"), TypeError);
});

test("without a network there is an explanation", async () => {
  const address = process.env.CACTUS_API;
  delete process.env.CACTUS_API;
  await assert.rejects(cactus.call("count"), /network/);
  process.env.CACTUS_API = address;
});
