// Pure logic for the AI section (design Artifact 3 A and D). No React, no DOM: tested with node --test.
import type { AiStatus, Gpu, GuiState, Model, Service } from "./types";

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

/** What a state line, diamond or button means; styles.css gives each role its colour. */
export type Tone = "online" | "wait" | "error" | "off";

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

/** One line for the select: "gemma3-4b-q8, 16k, 2070". */
export function modelLabel(model: Model): string {
  const where = model.gpus.length === 0 ? "CPU" : model.gpus.length === 1 ? model.gpus[0] : "both GPUs";
  return [model.id, ctxLabel(model.ctx), where].filter(Boolean).join(", ");
}

/** The line under a running model: "32k context, RTX 5070", with the state first when it isn't plain loaded. */
export function modelDetail(model: Model, gpus: Gpu[]): string {
  const state = model.state === "loading" ? "Loading" : model.state === "sleeping" ? "Sleeping" : "";
  const ctx = ctxLabel(model.ctx);
  const where =
    model.gpus.length === 0
      ? "CPU"
      : model.gpus.length === 1
        ? (gpus.find((g) => g.key === model.gpus[0])?.name ?? model.gpus[0])
        : "both GPUs";
  return [state, ctx && `${ctx} context`, where].filter(Boolean).join(", ");
}

export type ModelPart = {
  running: Model[];
  reason: string | null; // why no model is shown; null when one is running
  tone: Tone; // of the reason
  startLlama: boolean;
  choices: Model[]; // what the select offers; empty = no select and no button
  verb: "Load" | "Switch";
  locked: boolean; // a model is loading: the select and button wait
};

const LLAMA_DOWN: Record<Exclude<Service["state"], "active">, [reason: string, tone: Tone]> = {
  inactive: ["llama router is stopped", "off"],
  failed: ["llama router failed", "error"],
  activating: ["llama router is starting", "wait"],
  deactivating: ["llama router is stopping", "wait"],
  unknown: ["llama router state is unknown", "off"],
};

/** Everything the model part shows, from the llama service and the router's models. */
export function modelPart(status: AiStatus): ModelPart {
  const none = { running: [], startLlama: false, choices: [], verb: "Load" as const, locked: false };
  const llama = status.services.find((s) => s.id === "llama")?.state ?? "unknown";
  if (llama !== "active") {
    const [reason, tone] = LLAMA_DOWN[llama];
    return { ...none, reason, tone, startLlama: llama === "inactive" || llama === "failed" };
  }
  if (status.models === null) return { ...none, reason: "llama router isn't answering", tone: "wait" };
  const running = runningModels(status.models);
  const choices = status.models.filter((m) => !running.includes(m));
  const reason = running.length > 0 ? null : choices.length > 0 ? "Pick one to load" : "No models to pick from";
  return {
    running,
    reason,
    tone: "off",
    startLlama: false,
    choices,
    verb: running.length > 0 ? "Switch" : "Load",
    locked: running.some((m) => m.state === "loading"),
  };
}

const FULL_ABOVE = 0.9;

export type GpuView = { text: string; users: string; idle: boolean; pct: number; full: boolean };

/** A GPU's text and bar. Nothing used (a few MiB held by the driver don't count) reads as free memory. */
export function gpuView(gpu: Gpu, services: Service[]): GpuView {
  const gb = (mib: number) => (mib / 1024).toFixed(1);
  const names: string[] = gpu.units.map((u) => services.find((s) => s.id === u)?.label ?? u);
  if (gb(gpu.other_mib) !== "0.0") names.push(`${gb(gpu.other_mib)} GB other`);
  const users = names.join(", ");
  // The lab passes on null when nvidia-smi gave no number, whatever the type says.
  const used = gpu.vram_used_mib as number | null;
  const total = gpu.vram_total_mib as number | null;
  if (used === null || !total) return { text: "No reading", users, idle: true, pct: 0, full: false };
  if (gb(used) === "0.0" && users === "") {
    return { text: `${Math.round(total / 1024)} GB free`, users, idle: true, pct: 0, full: false };
  }
  return {
    text: `${gb(used)} of ${Math.round(total / 1024)} GB`,
    users,
    idle: false,
    pct: Math.min(100, (100 * used) / total),
    full: used / total > FULL_ABOVE,
  };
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

/** The running (or starting) services that starting this one would stop. */
export function startStops(service: Service, services: Service[]): Service[] {
  return services.filter((o) => (service.conflicts ?? []).includes(o.id) && (o.state === "active" || o.state === "activating"));
}

const UP = new Set<Service["state"]>(["active", "activating", "deactivating"]);

export type ServiceGroup = { title: "Running" | "Stopped"; services: Service[] };

/** Running first, then stopped, each in the backend's order. Empty groups are left out. */
export function groupServices(services: Service[]): ServiceGroup[] {
  const groups: ServiceGroup[] = [
    { title: "Running", services: services.filter((s) => UP.has(s.state)) },
    { title: "Stopped", services: services.filter((s) => !UP.has(s.state)) },
  ];
  return groups.filter((g) => g.services.length > 0);
}

/**
 * Text and tone for a service row. text is null when the group heading already says it.
 * A web app can be active without being ready to use.
 */
export function serviceLine(s: Service): { text: string | null; tone: Tone } {
  switch (s.state) {
    case "active":
      if (s.readiness === "warming") return { text: "Warming up", tone: "wait" };
      if (s.readiness === "failed") return { text: "Failed", tone: "error" };
      return { text: null, tone: "online" };
    case "inactive":
      return { text: null, tone: "off" };
    case "activating":
      return { text: "Starting", tone: "wait" };
    case "deactivating":
      return { text: "Stopping", tone: "wait" };
    case "failed":
      return { text: "Failed", tone: "error" };
    default:
      return { text: "Unknown", tone: "off" };
  }
}

// The lab's error codes in plain words. "failed" says nothing beyond "Failed to ...".
const ERROR_WORDS: Record<string, string> = {
  not_ready: "Battlestation isn't ready",
  unknown_unit: "unknown service",
  unknown_model: "unknown model",
  llama_not_running: "llama router isn't running",
  already_running: "already running",
  busy: "busy, try again in a moment",
  failed: "",
};

/** "Failed to start: exit code 1". what is the action; the Pi sends free text in error, the lab a code. */
export function errorText(what: string, r: { error?: string; detail?: string }): string {
  const why = r.error ? (ERROR_WORDS[r.error] ?? r.error) : "";
  const detail = r.detail === "timeout" ? "no answer in time" : (r.detail ?? "");
  const reason = why && detail ? `${why} (${detail})` : why || detail;
  return reason ? `Failed to ${what}: ${reason}` : `Failed to ${what}`;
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
  tone: Tone;
  button: { label: string; kind: "guistart" | "guistop" | "busy" };
};

/** State line and secondary button for each desktop state: the table in Artifact 3 D. */
export function guiRow(gui: Exclude<GuiState, "unknown">): GuiRow {
  switch (gui) {
    case "on":
      return { line: "Online, desktop", tone: "online", button: { label: "Stop GUI", kind: "guistop" } };
    case "off":
      return { line: "Online, headless", tone: "online", button: { label: "Start GUI", kind: "guistart" } };
    case "starting":
      return { line: "Online, desktop starting", tone: "wait", button: { label: "Starting…", kind: "busy" } };
    case "stopping":
      return { line: "Online, desktop stopping", tone: "wait", button: { label: "Stopping…", kind: "busy" } };
    case "failed":
      return { line: "Online, desktop failed", tone: "error", button: { label: "Start GUI", kind: "guistart" } };
  }
}
