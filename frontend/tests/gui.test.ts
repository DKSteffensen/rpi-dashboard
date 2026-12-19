// v0.3 tests: headless power-on, desktop state, Start/Stop GUI (docs/v0.3-design.md 21-26, T4 contract).
// Run from frontend/: node --test tests/*.test.ts
import { test } from "node:test";
import assert from "node:assert/strict";
import { ARM_MS, guiPart, guiRow, needsTwoTaps, tapArm, type LabView, type PiView } from "../src/ai/logic.ts";
import { postGui } from "../src/ai/api.ts";
import { postAction } from "../src/api.ts";

const status = (over: Record<string, unknown> = {}) =>
  ({ reachable: true, checked_at: "2026-12-19T00:00:00Z", gpus: [], services: [], models: null, gui: "on", ...over }) as any;
const lab = (over: Record<string, unknown> = {}): LabView => ({ kind: "ok", status: status(over) });
const piOn: PiView = { kind: "ok", bsOnline: true };
const piOff: PiView = { kind: "ok", bsOnline: false };

test("guiRow: all five rows", () => {
  assert.deepEqual(guiRow("on"), { line: "ONLINE · DESKTOP", tone: "green", button: { label: "Stop GUI", kind: "guistop" } });
  assert.deepEqual(guiRow("off"), { line: "ONLINE · HEADLESS", tone: "green", button: { label: "Start GUI", kind: "guistart" } });
  assert.deepEqual(guiRow("starting"), {
    line: "ONLINE · DESKTOP STARTING",
    tone: "amber",
    button: { label: "Starting…", kind: "busy" },
  });
  assert.deepEqual(guiRow("stopping"), {
    line: "ONLINE · DESKTOP STOPPING",
    tone: "amber",
    button: { label: "Stopping…", kind: "busy" },
  });
  assert.deepEqual(guiRow("failed"), { line: "ONLINE · DESKTOP FAILED", tone: "red", button: { label: "Start GUI", kind: "guistart" } });
});

test("design 21: bs online, lab gui off -> HEADLESS + Start GUI", () => {
  const g = guiPart(true, piOn, lab({ gui: "off" }));
  assert.equal(g, "off");
  assert.equal(guiRow(g as "off").line, "ONLINE · HEADLESS");
  assert.equal(guiRow(g as "off").button.label, "Start GUI");
});

test("design 22: lab error, unknown, reachable false, gui unknown or missing -> null", () => {
  assert.equal(guiPart(true, piOn, { kind: "error" }), null);
  assert.equal(guiPart(true, piOn, { kind: "unknown" }), null);
  assert.equal(guiPart(true, piOn, lab({ reachable: false, gui: "unknown" })), null);
  assert.equal(guiPart(true, piOn, lab({ reachable: false, gui: "on" })), null);
  assert.equal(guiPart(true, piOn, lab({ gui: "unknown" })), null);
  const missing = status();
  delete missing.gui;
  assert.equal(guiPart(true, piOn, { kind: "ok", status: missing }), null);
});

test("design 23: bs offline while lab still says on -> null", () => {
  assert.equal(guiPart(true, piOff, lab({ gui: "on" })), null);
  assert.equal(guiPart(true, { kind: "error" }, lab({ gui: "on" })), null);
  assert.equal(guiPart(true, { kind: "unknown" }, lab({ gui: "on" })), null);
});

test("design 25: machine without headless (p53) never gets a GUI part", () => {
  for (const g of ["on", "off", "starting", "stopping", "failed"]) {
    assert.equal(guiPart(false, piOn, lab({ gui: g })), null);
  }
});

test("every gui value in the table returns itself", () => {
  for (const g of ["on", "off", "starting", "stopping", "failed"]) {
    assert.equal(guiPart(true, piOn, lab({ gui: g })), g);
  }
});

test("design 24: Stop GUI arms, second tap within ARM_MS runs; Start GUI and Headless are one tap", () => {
  assert.equal(needsTwoTaps("guistop", null), true);
  assert.equal(needsTwoTaps("guistart", null), false);
  assert.equal(needsTwoTaps("poweron_headless", null), false);
  const first = tapArm(null, "guistop:bs", 1000);
  assert.equal(first.run, false);
  assert.deepEqual(first.arm, { id: "guistop:bs", until: 1000 + ARM_MS });
  const second = tapArm(first.arm, "guistop:bs", 1000 + ARM_MS - 1);
  assert.equal(second.run, true);
  assert.equal(second.arm, null);
  const late = tapArm(first.arm, "guistop:bs", 1000 + ARM_MS);
  assert.equal(late.run, false);
});

test("design 26: postAction sends the mode, {} without", async () => {
  const seen: { url: string; init: RequestInit }[] = [];
  const orig = globalThis.fetch;
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    seen.push({ url: String(url), init });
    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  }) as typeof fetch;
  try {
    assert.deepEqual(await postAction("wake", "bs", "headless"), { ok: true });
    assert.deepEqual(await postAction("wake", "bs"), { ok: true });
  } finally {
    globalThis.fetch = orig;
  }
  assert.equal(seen[0].url, "/api/wake/bs");
  assert.equal(seen[0].init.method, "POST");
  assert.equal(seen[0].init.body, '{"mode":"headless"}');
  assert.equal((seen[0].init.headers as Record<string, string>)["Content-Type"], "application/json");
  assert.equal(seen[1].url, "/api/wake/bs");
  assert.equal(seen[1].init.body, "{}");
});

test("postGui posts {} to /api/lab/gui/<verb> and passes a 503 through", async () => {
  let url = "";
  let body: unknown;
  const r = await postGui("stop", (async (u: string, init: RequestInit) => {
    url = String(u);
    body = init.body;
    return new Response(JSON.stringify({ ok: false, error: "not_ready" }), { status: 503 });
  }) as typeof fetch);
  assert.equal(url, "/api/lab/gui/stop");
  assert.equal(body, "{}");
  assert.deepEqual(r, { ok: false, error: "not_ready" });
});
