// Tests for frontend/src/ai/api.ts. Pre-written with task T8: workers must not edit.
import { test } from "node:test";
import assert from "node:assert/strict";
import { ACTION_TIMEOUT_MS, LAB_TIMEOUT_MS, fetchLabStatus, postLab } from "../src/ai/api.ts";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const good = { reachable: true, checked_at: "2026-12-17T00:00:00Z", gpus: [], services: [], models: null };
const hang: typeof fetch = (_url, init) =>
  new Promise((_res, rej) => {
    init?.signal?.addEventListener("abort", () => rej(new DOMException("aborted", "AbortError")));
  });

test("timeouts", () => {
  assert.equal(LAB_TIMEOUT_MS, 8000);
  assert.equal(ACTION_TIMEOUT_MS, 75000);
});

test("lab status ok", async () => {
  let url = "";
  const r = await fetchLabStatus(async (u) => ((url = String(u)), json(good)));
  assert.equal(url, "/api/lab/ai/status");
  assert.deepEqual(r, { kind: "ok", status: good });
});

test("lab status: non-2xx, non-JSON, wrong shape, network error -> error (design test 15)", async () => {
  assert.deepEqual(await fetchLabStatus(async () => json({ ok: false }, 404)), { kind: "error" });
  assert.deepEqual(await fetchLabStatus(async () => json(good, 502)), { kind: "error" });
  assert.deepEqual(await fetchLabStatus(async () => new Response("<html>", { status: 200 })), { kind: "error" });
  assert.deepEqual(await fetchLabStatus(async () => json({ hello: 1 })), { kind: "error" });
  assert.deepEqual(
    await fetchLabStatus(async () => {
      throw new TypeError("network");
    }),
    { kind: "error" },
  );
});

test("lab status times out -> error", async () => {
  const t = Date.now();
  assert.deepEqual(await fetchLabStatus(hang, 50), { kind: "error" });
  assert.ok(Date.now() - t < 2000);
});

test("postLab sends JSON and returns the ActionResult", async () => {
  let seen: { url: string; init?: RequestInit } | null = null;
  const r = await postLab("/api/lab/ai/models/load", { model: "m1" }, async (u, init) => {
    seen = { url: String(u), init };
    return json({ ok: false, error: "busy" }, 409);
  });
  assert.deepEqual(r, { ok: false, error: "busy" });
  assert.equal(seen!.url, "/api/lab/ai/models/load");
  assert.equal(seen!.init?.method, "POST");
  assert.equal(new Headers(seen!.init?.headers).get("Content-Type"), "application/json");
  assert.deepEqual(JSON.parse(String(seen!.init?.body)), { model: "m1" });
});

test("postLab: network error, non-JSON or timeout -> failed", async () => {
  const net = await postLab("/x", {}, async () => {
    throw new TypeError("network");
  });
  assert.equal(net.ok, false);
  assert.equal(!net.ok && net.error, "failed");
  const html = await postLab("/x", {}, async () => new Response("<html>", { status: 502 }));
  assert.equal(!html.ok && html.error, "failed");
  const slow = await postLab("/x", {}, hang, 50);
  assert.equal(!slow.ok && slow.error, "failed");
  assert.equal(!slow.ok && slow.detail, "timeout");
});
