// Fetch helpers for the lab API. Never reject: failures become {kind:"error"} or a failed ActionResult.
import type { ActionResult, AiStatus } from "./types";
import type { LabView } from "./logic";

export const LAB_TIMEOUT_MS = 8000;
export const ACTION_TIMEOUT_MS = 75000;

async function withTimeout<T>(timeoutMs: number, run: (signal: AbortSignal) => Promise<T>): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    return await run(ctrl.signal);
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchLabStatus(fetchFn: typeof fetch = fetch, timeoutMs: number = LAB_TIMEOUT_MS): Promise<LabView> {
  try {
    return await withTimeout(timeoutMs, async (signal) => {
      const res = await fetchFn("/api/lab/ai/status", { signal });
      if (!res.ok) return { kind: "error" };
      const body: unknown = await res.json();
      if (body !== null && typeof body === "object" && typeof (body as AiStatus).reachable === "boolean") {
        return { kind: "ok", status: body as AiStatus };
      }
      return { kind: "error" };
    });
  } catch {
    return { kind: "error" };
  }
}

export async function postLab(
  path: string,
  body: unknown,
  fetchFn: typeof fetch = fetch,
  timeoutMs: number = ACTION_TIMEOUT_MS,
): Promise<ActionResult> {
  let timedOut = false;
  try {
    return await withTimeout(timeoutMs, async (signal) => {
      signal.addEventListener("abort", () => (timedOut = true));
      const res = await fetchFn(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal,
      });
      let data: unknown;
      try {
        data = await res.json();
      } catch {
        return { ok: false, error: "failed", detail: `HTTP ${res.status}` };
      }
      if (data !== null && typeof data === "object" && typeof (data as { ok?: unknown }).ok === "boolean") {
        return data as ActionResult;
      }
      return { ok: false, error: "failed", detail: `HTTP ${res.status}` };
    });
  } catch (e) {
    return { ok: false, error: "failed", detail: timedOut ? "timeout" : e instanceof Error ? e.message : "network" };
  }
}

/** POST /api/lab/gui/<verb>: start or stop battlestation's desktop (v0.3). */
export function postGui(
  verb: "start" | "stop",
  fetchFn: typeof fetch = fetch,
  timeoutMs: number = ACTION_TIMEOUT_MS,
): Promise<ActionResult> {
  return postLab(`/api/lab/gui/${verb}`, {}, fetchFn, timeoutMs);
}
