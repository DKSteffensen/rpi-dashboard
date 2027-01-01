// Pure logic for the AI section (design Artifact 3 A and D). No React, no DOM: tested with node --test.
import type { AiStatus, GuiState, Model, Service } from "./types";

export type PiView = { kind: "unknown" } | { kind: "error" } | { kind: "ok"; bsOnline: boolean };
export type LabView = { kind: "unknown" } | { kind: "error" } | { kind: "ok"; status: AiStatus };
export type PanelState = "CHECKING" | "OFFLINE" | "LAB_UNREACHABLE" | "NOT_READY" | "PANEL";
export type TwoTapAction =
  | "shutdown"
  | "stop"
  | "unload"
  | "load"
  | "poweron"
  | "start"
  | "guistop"
  | "guistart"
  | "poweron_headless";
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
    case "guistop":
      return true;
    case "guistart":
    case "poweron_headless":
      return false;
    case "load":
      return runningModels(models).length > 0;
    default:
      return false;
  }
}

/** True when starting this service would stop another one that is running or on its way up. */
export function startStopsOther(service: Service, services: Service[]): boolean {
  return services.some((o) => (service.conflicts ?? []).includes(o.id) && (o.state === "active" || o.state === "activating"));
}

/** Text and colour for a service row. A web app can be active without being ready to use. */
export function serviceLine(s: Service): { text: string; tone: "green" | "grey" | "amber" | "red" } {
  switch (s.state) {
    case "active":
      if (s.readiness === "warming") return { text: "WARMING UP…", tone: "amber" };
      if (s.readiness === "failed") return { text: "FAILED", tone: "red" };
      return { text: "RUNNING", tone: "green" };
    case "inactive":
      return { text: "STOPPED", tone: "grey" };
    case "activating":
      return { text: "STARTING…", tone: "amber" };
    case "deactivating":
      return { text: "STOPPING…", tone: "amber" };
    case "failed":
      return { text: "FAILED", tone: "red" };
    default:
      return { text: "UNKNOWN", tone: "grey" };
  }
}

/** One tap on a two-tap button: the second tap on the same armed button within ARM_MS runs it. */
export function tapArm(arm: Arm, id: string, now: number): { arm: Arm; run: boolean } {
  if (arm !== null && arm.id === id && now < arm.until) return { arm: null, run: true };
  return { arm: { id, until: now + ARM_MS }, run: false };
}

/**
 * The desktop part of a machine card (v0.3 Artifact 3 D), or null to show none.
 * Null unless the machine supports headless, the Pi says battlestation is online,
 * and the lab answered with reachable true and a known gui state. The card checks
 * "not waiting" itself.
 */
export function guiPart(machineHeadless: boolean, pi: PiView, lab: LabView): GuiState | null {
  if (!machineHeadless) return null;
  if (pi.kind !== "ok" || !pi.bsOnline) return null;
  if (lab.kind !== "ok" || !lab.status.reachable) return null;
  const gui = lab.status.gui ?? "unknown";
  return gui === "unknown" ? null : gui;
}

export type GuiRow = {
  line: string;
  tone: "green" | "amber" | "red";
  button: { label: string; kind: "guistart" | "guistop" | "busy" };
};

/** State line and secondary button for each desktop state: the table in Artifact 3 D. */
export function guiRow(gui: Exclude<GuiState, "unknown">): GuiRow {
  switch (gui) {
    case "on":
      return { line: "ONLINE · DESKTOP", tone: "green", button: { label: "Stop GUI", kind: "guistop" } };
    case "off":
      return { line: "ONLINE · HEADLESS", tone: "green", button: { label: "Start GUI", kind: "guistart" } };
    case "starting":
      return { line: "ONLINE · DESKTOP STARTING", tone: "amber", button: { label: "Starting…", kind: "busy" } };
    case "stopping":
      return { line: "ONLINE · DESKTOP STOPPING", tone: "amber", button: { label: "Stopping…", kind: "busy" } };
    case "failed":
      return { line: "ONLINE · DESKTOP FAILED", tone: "red", button: { label: "Start GUI", kind: "guistart" } };
  }
}
