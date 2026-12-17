// Pure logic for the AI section (design Artifact 3 A and D). No React, no DOM: tested with node --test.
import type { AiStatus, Model } from "./types";

export type PiView = { kind: "unknown" } | { kind: "error" } | { kind: "ok"; bsOnline: boolean };
export type LabView = { kind: "unknown" } | { kind: "error" } | { kind: "ok"; status: AiStatus };
export type PanelState = "CHECKING" | "OFFLINE" | "LAB_UNREACHABLE" | "NOT_READY" | "PANEL";
export type TwoTapAction = "shutdown" | "stop" | "unload" | "load" | "poweron" | "start";
export type Arm = { id: string; until: number } | null;

export const ARM_MS = 5000;

/** What the AI section shows; first match wins (Artifact 3 A). */
export function panelState(pi: PiView, lab: LabView): PanelState {
  if (pi.kind !== "ok") return "CHECKING";
  if (!pi.bsOnline) return "OFFLINE";
  if (lab.kind === "error") return "LAB_UNREACHABLE";
  if (lab.kind === "unknown") return "CHECKING";
  if (!lab.status.reachable) return "NOT_READY";
  return "PANEL";
}

/** Text instead of the model list, or null when the list can be shown. */
export function modelBoxMessage(status: AiStatus): string | null {
  const llama = status.services.find((s) => s.id === "llama")?.state ?? "unknown";
  if (llama === "activating") return "llama is starting";
  if (llama === "failed") return "llama failed";
  if (llama !== "active") return "llama is stopped";
  if (status.models === null) return "Router not answering";
  return null;
}

const RUNNING = new Set<Model["state"]>(["loaded", "loading", "sleeping"]);

export function runningModels(models: Model[] | null): Model[] {
  return (models ?? []).filter((m) => RUNNING.has(m.state));
}

/** 16384 -> "16k", 65536 -> "64k"; null/undefined/0 -> "" (nothing to show). */
export function ctxLabel(ctx: number | null | undefined): string {
  if (!ctx || ctx <= 0) return "";
  const k = Math.round(ctx / 1024);
  return k >= 1 ? `${k}k` : String(ctx);
}

export function modelLabel(model: Model): string {
  const where = model.gpus.length === 0 ? "CPU" : model.gpus.length === 1 ? model.gpus[0] : "both GPUs";
  const ctx = ctxLabel(model.ctx);
  return ctx ? `${model.id} · ${ctx} · ${where}` : `${model.id} · ${where}`;
}

export function needsTwoTaps(action: TwoTapAction, models: Model[] | null): boolean {
  switch (action) {
    case "shutdown":
    case "stop":
    case "unload":
      return true;
    case "load":
      return runningModels(models).length > 0;
    default:
      return false;
  }
}

/** One tap on a two-tap button: the second tap on the same armed button within ARM_MS runs it. */
export function tapArm(arm: Arm, id: string, now: number): { arm: Arm; run: boolean } {
  if (arm !== null && arm.id === id && now < arm.until) return { arm: null, run: true };
  return { arm: { id, until: now + ARM_MS }, run: false };
}
