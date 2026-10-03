export type MachineStatus = { online: boolean; name: string; ip: string; checked_at: number };
// Keyed by machine id, in the order the backend returns them.
export type Status = Record<string, MachineStatus>;
export type ActionType = "wake" | "shutdown";
export type ActionResult = { ok: boolean; error?: string };

export async function fetchStatus(): Promise<Status> {
  const res = await fetch("/api/status");
  return res.json();
}

export async function postAction(type: ActionType, key: string): Promise<ActionResult> {
  const res = await fetch(`/api/${type}/${key}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
  return res.json();
}
