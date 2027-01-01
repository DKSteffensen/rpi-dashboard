// Music rows: two taps when a start would stop the other app, and the row text.
import { test } from "node:test";
import assert from "node:assert/strict";
import { serviceLine, startStops } from "../src/ai/logic.ts";

const svc = (id: string, state: string, over: Record<string, unknown> = {}) => ({ id, label: id, gpu: "5070", state, ...over }) as any;

test("starting a music app needs two taps only while the other one is up", () => {
  const ace = svc("ace-music", "inactive", { conflicts: ["yue2-groove"] });
  for (const [state, expected] of [
    ["active", true],
    ["activating", true],
    ["deactivating", false],
    ["inactive", false],
    ["failed", false],
    ["unknown", false],
  ] as const) {
    assert.equal(startStops(ace, [ace, svc("yue2-groove", state)]).length > 0, expected, state);
  }
  assert.deepEqual(startStops(ace, [ace, svc("comfyui@5070", "active")]), []);
  assert.deepEqual(startStops(svc("chatterbox", "inactive"), [svc("yue2-groove", "active")]), []);
});

test("row text: active is not the same as ready", () => {
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: "warming" })), { text: "Warming up", tone: "wait" });
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: "failed" })), { text: "Failed", tone: "error" });
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: "ready" })), { text: null, tone: "online" });
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: null })), { text: null, tone: "online" });
  assert.deepEqual(serviceLine(svc("llama", "active")), { text: null, tone: "online" });
  assert.deepEqual(serviceLine(svc("ace-music", "inactive", { readiness: "warming" })), { text: null, tone: "off" });
});
