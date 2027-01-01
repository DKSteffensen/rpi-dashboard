// Music rows: two taps when a start would stop the other app, and the row text.
import { test } from "node:test";
import assert from "node:assert/strict";
import { serviceLine, startStopsOther } from "../src/ai/logic.ts";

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
    assert.equal(startStopsOther(ace, [ace, svc("yue2-groove", state)]), expected, state);
  }
  assert.equal(startStopsOther(ace, [ace, svc("comfyui@5070", "active")]), false);
  assert.equal(startStopsOther(svc("chatterbox", "inactive"), [svc("yue2-groove", "active")]), false);
});

test("row text: active is not the same as ready", () => {
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: "warming" })), { text: "WARMING UP…", tone: "amber" });
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: "failed" })), { text: "FAILED", tone: "red" });
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: "ready" })), { text: "RUNNING", tone: "green" });
  assert.deepEqual(serviceLine(svc("ace-music", "active", { readiness: null })), { text: "RUNNING", tone: "green" });
  assert.deepEqual(serviceLine(svc("llama", "active")), { text: "RUNNING", tone: "green" });
  assert.deepEqual(serviceLine(svc("ace-music", "inactive", { readiness: "warming" })), { text: "STOPPED", tone: "grey" });
});
