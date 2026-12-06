export type MachineStatus = { online: boolean; name: string; ip: string; checked_at: number };
// Keyed by machine id, in the order the backend returns them.
export type Status = Record<string, MachineStatus>;
export type ActionType = "wake" | "shutdown";
export type ActionResult = { ok: boolean; error?: string };

// serverTime is the server's clock (Date header, unix seconds) or null if it is missing.
// checked_at is stamped by the backend, so ages must be measured against the same clock.
export type StatusResponse = { status: Status; serverTime: number | null };

export async function fetchStatus(): Promise<StatusResponse> {
  const res = await fetch("/api/status");
  const parsed = Date.parse(res.headers.get("Date") ?? "");
  return { status: await res.json(), serverTime: Number.isNaN(parsed) ? null : parsed / 1000 };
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

export async function postAction(type: ActionType, key: string): Promise<ActionResult> {
  const res = await fetch(`/api/${type}/${key}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
  return res.json();
}
