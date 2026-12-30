import test from "node:test";
import assert from "node:assert/strict";
import { consumeEvents } from "../src/stream.js";

function body(text) {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({
    start(ctrl) {
      for (const byte of bytes) ctrl.enqueue(Uint8Array.of(byte));
      ctrl.close();
    }
  });
}

test("UTF-8 split byte-by-byte and final line without newline", async () => {
  const events = [];
  await consumeEvents(body('{"type":"token","content":"₹ हिन्दी"}\r\n\n{"type":"done"}'), x => events.push(x));
  assert.deepEqual(events, [{type: "token", content: "₹ हिन्दी"}]);
});
test("truncated stream rejects", async () => {
  await assert.rejects(consumeEvents(body('{"type":"token","content":"part"}\n'), () => {}), /connection ended/);
});
test("server error is surfaced", async () => {
  await assert.rejects(consumeEvents(body('{"type":"error","message":"Model disconnected"}'), () => {}), /Model disconnected/);
});
test("malformed event rejects", async () => {
  await assert.rejects(consumeEvents(body('not JSON\n'), () => {}), SyntaxError);
});
