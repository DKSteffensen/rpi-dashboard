// Lime redesign (docs/redesign-2027-01/TASK.md): grouping, GPU text, model part, error text, row states.
import { test } from "node:test";
import assert from "node:assert/strict";
import { errorText, gpuView, groupServices, modelDetail, modelPart, needsTwoTaps, serviceLine } from "../src/ai/logic.ts";

const svc = (id: string, state: string, over: Record<string, unknown> = {}) => ({ id, label: id, gpu: null, state, ...over }) as any;
const ids = (l: { id: string }[]) => l.map((s) => s.id);

test("services: running and stopped groups, backend order kept", () => {
  const all = [
    svc("a", "inactive"),
    svc("b", "deactivating"),
    svc("c", "failed"),
    svc("d", "active"),
    svc("e", "unknown"),
    svc("f", "activating"),
  ];
  const g = groupServices(all);
  assert.deepEqual(g.map((x) => x.title), ["Running", "Stopped"]);
  assert.deepEqual(ids(g[0].services), ["b", "d", "f"]);
  assert.deepEqual(ids(g[1].services), ["a", "c", "e"]);
});

test("services: an empty group is left out, so it gets no heading", () => {
  assert.deepEqual(groupServices([svc("a", "active")]).map((g) => g.title), ["Running"]);
  assert.deepEqual(groupServices([svc("a", "failed")]).map((g) => g.title), ["Stopped"]);
  assert.deepEqual(groupServices([]), []);
});

test("service row: text only when the group doesn't already say it", () => {
  assert.deepEqual(serviceLine(svc("a", "active")), { text: null, tone: "online" });
  assert.deepEqual(serviceLine(svc("a", "inactive")), { text: null, tone: "off" });
  assert.deepEqual(serviceLine(svc("a", "activating")), { text: "Starting", tone: "wait" });
  assert.deepEqual(serviceLine(svc("a", "deactivating")), { text: "Stopping", tone: "wait" });
  assert.deepEqual(serviceLine(svc("a", "failed")), { text: "Failed", tone: "error" });
  assert.deepEqual(serviceLine(svc("a", "unknown")), { text: "Unknown", tone: "off" });
});

const gpu = (used: number | null, total: number | null, units: string[] = [], other = 0) =>
  ({ key: "5070", name: "RTX 5070", vram_used_mib: used, vram_total_mib: total, units, other_mib: other }) as any;
const services = [svc("llama", "active", { label: "llama router" }), svc("comfyui@5070", "active", { label: "ComfyUI 5070" })];

test("GPU text: used of total, or free when nothing is used", () => {
  const v = gpuView(gpu(10410, 12227, ["llama", "comfyui@5070"], 310), services);
  assert.equal(v.text, "10.2 of 12 GB");
  assert.equal(v.users, "llama router, ComfyUI 5070, 0.3 GB other");
  assert.equal(v.idle, false);
  const free = gpuView(gpu(0, 8192), services);
  assert.deepEqual(free, { text: "8 GB free", users: "", idle: true, pct: 0, full: false });
  // A few MiB held by the driver isn't use, and "0.0 GB other" says nothing.
  assert.deepEqual(gpuView(gpu(4, 8192, [], 4), services), free);
  // A service on the GPU counts as use, however little it holds.
  assert.equal(gpuView(gpu(20, 8192, ["llama"]), services).text, "0.0 of 8 GB");
  assert.equal(gpuView(gpu(20, 8192, ["gone"]), services).users, "gone");
});

test("GPU bar: full only over 90 %, never wider than the bar", () => {
  assert.equal(gpuView(gpu(900, 1000), []).full, false);
  assert.equal(gpuView(gpu(901, 1000), []).full, true);
  assert.equal(gpuView(gpu(500, 1000), []).pct, 50);
  assert.equal(gpuView(gpu(1200, 1000), []).pct, 100);
});

test("GPU without a memory reading doesn't claim to be free", () => {
  for (const g of [gpu(null, null), gpu(null, 8192), gpu(0, 0)]) {
    const v = gpuView(g, []);
    assert.equal(v.text, "No reading");
    assert.equal(v.pct, 0);
    assert.equal(v.full, false);
  }
});

const model = (id: string, state: string) => ({ id, gpus: ["5070"], state, ctx: 32768 }) as any;
const status = (llama: string, models: any[] | null) =>
  ({ reachable: true, checked_at: "", gpus: [], services: [svc("llama", llama)], models, gui: "on" }) as any;

test("model part: llama stopped or failed offers Start llama and no select", () => {
  assert.deepEqual(modelPart(status("inactive", null)), {
    running: [], reason: "llama router is stopped", tone: "off", startLlama: true, choices: [], verb: "Load", locked: false,
  });
  const failed = modelPart(status("failed", null));
  assert.equal(failed.reason, "llama router failed");
  assert.equal(failed.tone, "error");
  assert.equal(failed.startLlama, true);
});

test("model part: starting, stopping, unknown or a silent router give the reason and nothing to tap", () => {
  for (const [state, reason, tone] of [
    ["activating", "llama router is starting", "wait"],
    ["deactivating", "llama router is stopping", "wait"],
    ["unknown", "llama router state is unknown", "off"],
    ["active", "llama router isn't answering", "wait"],
  ] as const) {
    const p = modelPart(status(state, null));
    assert.deepEqual([p.reason, p.tone, p.startLlama, p.choices], [reason, tone, false, []], state);
  }
  // A models list left over from before the stop is not offered.
  assert.deepEqual(modelPart(status("inactive", [model("a", "loaded")])).choices, []);
  assert.deepEqual(modelPart(status("inactive", [model("a", "loaded")])).running, []);
});

test("model part: no llama service at all is unknown, not a crash", () => {
  assert.equal(modelPart({ ...status("active", []), services: [] }).reason, "llama router state is unknown");
});

test("model part: Switch when a model is loaded, Load when none is, same rule as the two taps", () => {
  const on = [model("a", "loaded"), model("b", "unloaded")];
  const p = modelPart(status("active", on));
  assert.deepEqual([ids(p.running), ids(p.choices), p.verb, p.reason, p.locked], [["a"], ["b"], "Switch", null, false]);
  assert.equal(needsTwoTaps("load", on), true);
  const none = [model("a", "unloaded"), model("b", "failed")];
  const q = modelPart(status("active", none));
  assert.deepEqual([ids(q.running), ids(q.choices), q.verb, q.reason], [[], ["a", "b"], "Load", "Pick one to load"]);
  assert.equal(needsTwoTaps("load", none), false);
});

test("model part: locked while a model loads; nothing to pick", () => {
  assert.equal(modelPart(status("active", [model("a", "loading"), model("b", "unloaded")])).locked, true);
  assert.deepEqual(modelPart(status("active", [model("a", "loaded")])).choices, []);
  const empty = modelPart(status("active", []));
  assert.deepEqual([empty.reason, empty.choices], ["No models to pick from", []]);
});

test("loaded model: context, GPU name and state", () => {
  const gpus = [gpu(0, 12227)];
  const m = (over: Record<string, unknown>) => ({ id: "q", gpus: ["5070"], state: "loaded", ctx: 32768, ...over }) as any;
  assert.equal(modelDetail(m({}), gpus), "32k context, RTX 5070");
  assert.equal(modelDetail(m({ ctx: null }), gpus), "RTX 5070");
  assert.equal(modelDetail(m({ gpus: ["2070"] }), gpus), "32k context, 2070");
  assert.equal(modelDetail(m({ gpus: ["5070", "2070"] }), gpus), "32k context, both GPUs");
  assert.equal(modelDetail(m({ gpus: [] }), gpus), "32k context, CPU");
  assert.equal(modelDetail(m({ state: "loading" }), gpus), "Loading, 32k context, RTX 5070");
  assert.equal(modelDetail(m({ state: "sleeping" }), gpus), "Sleeping, 32k context, RTX 5070");
});

test("error text: plain words plus the backend's detail", () => {
  assert.equal(errorText("start", { error: "failed", detail: "exit code 1" }), "Failed to start: exit code 1");
  assert.equal(errorText("start", { error: "failed" }), "Failed to start");
  assert.equal(errorText("stop", { error: "not_ready" }), "Failed to stop: Battlestation isn't ready");
  assert.equal(errorText("switch", { error: "busy" }), "Failed to switch: busy, try again in a moment");
  assert.equal(errorText("load", { error: "unknown_model", detail: "x" }), "Failed to load: unknown model (x)");
  assert.equal(errorText("load", { error: "failed", detail: "timeout" }), "Failed to load: no answer in time");
  // The Pi sends free text in error; no error at all still reads as a sentence.
  assert.equal(errorText("power on", { error: "couldn't reach backend" }), "Failed to power on: couldn't reach backend");
  assert.equal(errorText("shut down", {}), "Failed to shut down");
});

test("error text: every lab error code has words, none leaks its underscores", () => {
  for (const error of ["not_ready", "unknown_unit", "unknown_model", "llama_not_running", "already_running", "busy", "failed"]) {
    assert.doesNotMatch(errorText("start", { error }), /_/, error);
  }
});
