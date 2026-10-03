export type Status = Record<string, { online: boolean; name: string }>;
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
