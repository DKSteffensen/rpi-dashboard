// Tests for frontend/src/ai/logic.ts. Pre-written with task T8: workers must not edit.
// Run from frontend/: node --test tests/*.test.ts   (Node >= 22.18 strips TypeScript types natively)
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  ARM_MS,
  ctxLabel,
  modelBoxMessage,
  modelLabel,
  needsTwoTaps,
  panelState,
  runningModels,
  tapArm,
} from "../src/ai/logic.ts";

const svc = (llama: string) => [
  { id: "llama", label: "llama router", gpu: null, state: llama },
  { id: "comfyui@5070", label: "ComfyUI 5070", gpu: "5070", state: "inactive" },
  { id: "comfyui@2070", label: "ComfyUI 2070", gpu: "2070", state: "inactive" },
  { id: "chatterbox", label: "Chatterbox", gpu: "2070", state: "inactive" },
];
const status = (over: Record<string, unknown> = {}) =>
  ({ reachable: true, checked_at: "2026-12-17T00:00:00Z", gpus: [], services: svc("active"), models: [], ...over }) as any;

const ok = { kind: "ok", bsOnline: true } as const;

test("precedence: Pi unknown or failed -> CHECKING", () => {
  assert.equal(panelState({ kind: "unknown" }, { kind: "ok", status: status() }), "CHECKING");
  assert.equal(panelState({ kind: "error" }, { kind: "error" }), "CHECKING");
});

test("precedence: BS offline wins over lab 502 (design test 14)", () => {
  assert.equal(panelState({ kind: "ok", bsOnline: false }, { kind: "error" }), "OFFLINE");
  assert.equal(panelState({ kind: "ok", bsOnline: false }, { kind: "ok", status: status() }), "OFFLINE");
});

test("precedence: BS online, lab failed -> LAB_UNREACHABLE (design test 15)", () => {
  assert.equal(panelState(ok, { kind: "error" }), "LAB_UNREACHABLE");
});

test("precedence: BS online, lab not fetched yet -> CHECKING", () => {
  assert.equal(panelState(ok, { kind: "unknown" }), "CHECKING");
});

test("precedence: not reachable -> NOT_READY, else PANEL", () => {
  assert.equal(panelState(ok, { kind: "ok", status: status({ reachable: false }) }), "NOT_READY");
  assert.equal(panelState(ok, { kind: "ok", status: status() }), "PANEL");
});

test("model box messages", () => {
  assert.equal(modelBoxMessage(status({ services: svc("activating"), models: null })), "llama is starting");
  assert.equal(modelBoxMessage(status({ services: svc("failed"), models: null })), "llama failed");
  for (const s of ["inactive", "deactivating", "unknown"]) {
    assert.equal(modelBoxMessage(status({ services: svc(s), models: null })), "llama is stopped", s);
  }
  assert.equal(modelBoxMessage(status({ models: null })), "Router not answering");
  assert.equal(modelBoxMessage(status({ models: [] })), null);
});

test("running models: loaded, loading and sleeping", () => {
  const ms = ["loaded", "loading", "sleeping", "unloaded", "failed", "unknown"].map((state, i) => ({
    id: "m" + i,
    gpus: ["5070"],
    state,
  })) as any;
  assert.deepEqual(
    runningModels(ms).map((m: any) => m.id),
    ["m0", "m1", "m2"],
  );
  assert.deepEqual(runningModels(null), []);
});

test("model label", () => {
  assert.equal(modelLabel({ id: "a", gpus: ["5070"], state: "unloaded" }), "a · 5070");
  assert.equal(modelLabel({ id: "b", gpus: ["5070", "2070"], state: "unloaded" }), "b · both GPUs");
  assert.equal(modelLabel({ id: "c", gpus: [], state: "unloaded" }), "c · CPU");
});

test("model label shows context as 16k / 32k / 64k and leaves it out when unknown", () => {
  const m = (ctx: number | null) => ({ id: "q", gpus: ["5070", "2070"], state: "unloaded", ctx }) as any;
  assert.equal(modelLabel(m(65536)), "q · 64k · both GPUs");
  assert.equal(modelLabel(m(16384)), "q · 16k · both GPUs");
  assert.equal(modelLabel(m(49152)), "q · 48k · both GPUs");
  assert.equal(modelLabel(m(262144)), "q · 256k · both GPUs");
  assert.equal(modelLabel(m(null)), "q · both GPUs");
  assert.equal(ctxLabel(0), "");
  assert.equal(ctxLabel(300), "300");
});

test("two taps vs one tap (design test 13)", () => {
  const loaded = [{ id: "m", gpus: ["5070"], state: "loaded" }] as any;
  const sleeping = [{ id: "m", gpus: ["5070"], state: "sleeping" }] as any;
  const idle = [{ id: "m", gpus: ["5070"], state: "unloaded" }] as any;
  for (const a of ["shutdown", "stop", "unload"] as const) assert.equal(needsTwoTaps(a, idle), true, a);
  for (const a of ["poweron", "start"] as const) assert.equal(needsTwoTaps(a, loaded), false, a);
  assert.equal(needsTwoTaps("load", loaded), true);
  assert.equal(needsTwoTaps("load", sleeping), true);
  assert.equal(needsTwoTaps("load", idle), false);
  assert.equal(needsTwoTaps("load", null), false);
});

test("arm: second tap within 5 s runs", () => {
  assert.equal(ARM_MS, 5000);
  const a = tapArm(null, "stop:llama", 1000);
  assert.equal(a.run, false);
  assert.deepEqual(a.arm, { id: "stop:llama", until: 6000 });
  const b = tapArm(a.arm, "stop:llama", 5999);
  assert.equal(b.run, true);
  assert.equal(b.arm, null);
});

test("arm: tap after 6 s arms again, does not run (design test 12)", () => {
  const a = tapArm(null, "stop:llama", 0);
  const b = tapArm(a.arm, "stop:llama", 6000);
  assert.equal(b.run, false);
  assert.deepEqual(b.arm, { id: "stop:llama", until: 11000 });
});

test("arm: exactly at the deadline does not run", () => {
  const a = tapArm(null, "x", 0);
  assert.equal(tapArm(a.arm, "x", 5000).run, false);
});

test("arm: arming another button disarms the first", () => {
  const a = tapArm(null, "stop:llama", 0);
  const b = tapArm(a.arm, "unload:m", 100);
  assert.equal(b.run, false);
  assert.deepEqual(b.arm, { id: "unload:m", until: 5100 });
  const c = tapArm(b.arm, "stop:llama", 200);
  assert.equal(c.run, false);
});
