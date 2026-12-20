export type MachineStatus = { online: boolean; name: string; ip: string; checked_at: number; headless: boolean };
export type BootMode = "desktop" | "headless";
// Keyed by machine id, in the order the backend returns them.
export type Status = Record<string, MachineStatus>;
export type ActionType = "wake" | "shutdown";
export type ActionResult = { ok: boolean; error?: string };

// serverTime is the server's clock (Date header, unix seconds) or null if it is missing.
// checked_at is stamped by the backend, so ages must be measured against the same clock.
export type StatusResponse = { status: Status; serverTime: number | null };

export const PI_TIMEOUT_MS = 8000;

/** GET /api/status with a timeout. Rejects on any failure (the caller marks the Pi as failed). */
export async function fetchStatus(timeoutMs = PI_TIMEOUT_MS): Promise<StatusResponse> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch("/api/status", { signal: ctrl.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const parsed = Date.parse(res.headers.get("Date") ?? "");
    return { status: await res.json(), serverTime: Number.isNaN(parsed) ? null : parsed / 1000 };
  } finally {
    clearTimeout(timer);
  }
}

/** The running commit from /api/health, or null if unknown or unreachable. */
export async function fetchCommit(): Promise<string | null> {
  try {
    const res = await fetch("/api/health");
    const { commit } = await res.json();
    return typeof commit === "string" && commit !== "" && commit !== "unknown" ? commit : null;
  } catch {
    return null;
  }
}

/**
 * POST a wake/shutdown. Never rejects: a failure comes back as {ok: false, error}.
 * mode (wake only) is sent as {"mode": mode}; without it the body is {} (a desktop wake).
 */
export async function postAction(type: ActionType, key: string, mode?: BootMode): Promise<ActionResult> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 30_000);
  try {
    const res = await fetch(`/api/${type}/${key}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: mode ? JSON.stringify({ mode }) : "{}",
      signal: ctrl.signal,
    });
    const data = await res.json();
    return typeof data?.ok === "boolean" ? data : { ok: false, error: `HTTP ${res.status}` };
  } catch {
    return { ok: false, error: "couldn't reach backend" };
  } finally {
    clearTimeout(timer);
  }
}
