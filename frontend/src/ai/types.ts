// Frozen data model for v0.2 (docs/v0.2-design.md, Artifact 1). Do not edit: changes go through the design's change procedure.

export type GpuKey = "5070" | "2070"; // config: CUDAn -> key, UUID -> key
export type UnitId = "llama" | "comfyui@5070" | "comfyui@2070" | "chatterbox";

export interface AiStatus { // GET /api/lab/ai/status
  reachable: boolean; // SSH wrapper answered
  checked_at: string; // ISO-8601 UTC, time of the fetch
  gpus: Gpu[]; // config order; [] if !reachable
  services: Service[]; // always all 4, whitelist order
  models: Model[] | null; // null = router not answering / llama not active
  gui: GuiState; // v0.3: battlestation's display manager; "unknown" when !reachable
}
export type GuiState = "on" | "off" | "starting" | "stopping" | "failed" | "unknown";
export interface Gpu {
  key: GpuKey;
  name: string; // "RTX 5070"
  vram_used_mib: number;
  vram_total_mib: number;
  units: UnitId[]; // whitelisted units holding VRAM
  other_mib: number; // VRAM held by non-whitelisted processes
}
export interface Service {
  id: UnitId;
  label: string; // "ComfyUI 5070"
  gpu: GpuKey | null; // llama: null
  state: "active" | "inactive" | "activating" | "deactivating" | "failed" | "unknown";
}
export interface Model {
  id: string; // router id
  gpus: GpuKey[];
  state: "loaded" | "loading" | "sleeping" | "unloaded" | "failed" | "unknown";
  ctx: number | null; // context tokens per request (--ctx-size / --parallel); null = unknown
}
export type ActionResult =
  | { ok: true }
  | {
      ok: false;
      detail?: string;
      error: "not_ready" | "unknown_unit" | "unknown_model" | "llama_not_running" | "already_running" | "busy" | "failed";
    };
