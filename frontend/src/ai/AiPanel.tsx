import { useState } from "react";
import { postLab } from "./api";
import { modelBoxMessage, modelLabel, needsTwoTaps, panelState, runningModels, serviceLine, startStops, type PiView } from "./logic";
import type { ActionResult, AiStatus, Gpu, Model, Service } from "./types";
import type { AiControls, TapOutcome } from "./useAiStatus";

type Props = { ai: AiControls; pi: PiView; burst: () => void };

export function outcome(r: ActionResult): TapOutcome {
  return r.ok ? { ok: true } : { ok: false, text: r.detail ? `${r.error}: ${r.detail}` : r.error };
}

/** An action button with the shared look: cyan action, red destructive, red filled when armed, amber while pending. */
export function ActionButton(props: {
  ai: AiControls;
  id: string;
  label: string;
  tone: "action" | "danger";
  disabled?: boolean;
  className?: string;
  onTap: () => void;
}) {
  const { ai, id } = props;
  const pending = ai.pending.has(id);
  const armed = ai.armedId === id;
  const cls = pending ? "busy" : armed ? "armed" : props.tone;
  return (
    <button className={`btn ${cls}${props.className ? ` ${props.className}` : ""}`} disabled={props.disabled || pending} onClick={props.onTap}>
      {pending ? "Working…" : armed ? "Confirm" : props.label}
    </button>
  );
}

function ErrorLine({ ai, card }: { ai: AiControls; card: string }) {
  return ai.error?.card === card ? <div className="err">{ai.error.text}</div> : null;
}

function Notice({ title, text, tone }: { title: string; text: string; tone?: "amber" }) {
  return (
    <div className="hud notice">
      <div className={`notice-title ${tone ?? ""}`}>{title}</div>
      <div className="notice-text">{text}</div>
    </div>
  );
}

export default function AiPanel({ ai, pi, burst }: Props) {
  const state = panelState(pi, ai.lab);
  return (
    <section className="section ai">
      <h2 className="section-title">[ AI CORE · BATTLESTATION ]</h2>
      {state === "CHECKING" && <Notice title="CHECKING" text="Waiting for status…" />}
      {state === "OFFLINE" && <Notice title="OFFLINE" text="Battlestation is off. Power it on under MACHINES to use AI." />}
      {state === "LAB_UNREACHABLE" && (
        <Notice title="LAB UNREACHABLE" tone="amber" text="Can't reach the lab service on P53. Retrying." />
      )}
      {state === "NOT_READY" && (
        <Notice title="NOT READY" tone="amber" text="Battlestation is on but not answering yet. Retrying." />
      )}
      {state === "PANEL" && ai.lab.kind === "ok" && <Panel ai={ai} status={ai.lab.status} burst={burst} />}
    </section>
  );
}

function Panel({ ai, status, burst }: { ai: AiControls; status: AiStatus; burst: () => void }) {
  return (
    // The wrappers only matter for the desktop grid; on a phone they stack exactly as one column.
    <div className="stack ai-grid">
      <div className="stack ai-gpus">
        {status.gpus.map((g) => (
          <GpuCard key={g.key} gpu={g} services={status.services} />
        ))}
      </div>
      <div className="stack ai-model">
        <h3 className="sub-title">MODEL</h3>
        <ModelBox ai={ai} status={status} burst={burst} />
      </div>
      <div className="stack ai-services">
        <h3 className="sub-title">SERVICES</h3>
        <Services ai={ai} services={status.services} burst={burst} />
      </div>
    </div>
  );
}

function GpuCard({ gpu, services }: { gpu: Gpu; services: Service[] }) {
  const pct = gpu.vram_total_mib > 0 ? Math.min(100, (100 * gpu.vram_used_mib) / gpu.vram_total_mib) : 0;
  const labels = gpu.units.map((u) => services.find((s) => s.id === u)?.label ?? u);
  let usedBy = labels.length > 0 ? "▸ IN USE BY: " + labels.join(", ") : "";
  if (gpu.other_mib > 0) usedBy = (usedBy ? usedBy + ", " : "▸ IN USE BY: ") + `other ${gpu.other_mib} MiB`;
  const idle = usedBy === "";
  return (
    <div className="hud gpu">
      <div className="gpu-head">
        <span className="name">{gpu.name}</span>
        <span className="vram">
          {(gpu.vram_used_mib / 1024).toFixed(1)} / {Math.round(gpu.vram_total_mib / 1024)} GB
        </span>
      </div>
      <div className="bar">
        <div className="bar-fill" style={{ width: `${pct}%` }} />
      </div>
      <div className={`used-by ${idle ? "idle" : ""}`}>{idle ? "▸ IDLE" : usedBy}</div>
    </div>
  );
}

function gpuText(m: Model): string {
  return modelLabel(m).slice(m.id.length + 3);
}

function ModelBox({ ai, status, burst }: { ai: AiControls; status: AiStatus; burst: () => void }) {
  const [picked, setPicked] = useState("");
  const message = modelBoxMessage(status);
  const llamaActive = status.services.find((s) => s.id === "llama")?.state === "active";
  const running = runningModels(status.models);
  const free = (status.models ?? []).filter((m) => !running.includes(m));
  const selected = free.some((m) => m.id === picked) ? picked : (free[0]?.id ?? "");
  const disabled = !llamaActive || running.some((m) => m.state === "loading") || free.length === 0;
  const card = "model";

  const act = (verb: "load" | "unload", model: string, twoTaps: boolean) =>
    ai.tap(`${verb}:${model}`, card, twoTaps, async () => outcome(await postLab(`/api/lab/ai/models/${verb}`, { model })), burst);

  return (
    <div>
      <div className="hud model">
        {message !== null ? (
          <div className={`model-msg ${message === "llama is starting" ? "amber" : message === "llama failed" ? "red" : ""}`}>
            {message === "llama is stopped" ? "llama is stopped. Start it under Services." : message}
          </div>
        ) : running.length === 0 ? (
          <div className="model-msg">No model loaded.</div>
        ) : (
          running.map((m) => (
            <div className="row" key={m.id}>
              <span className={`diamond ${m.state === "loading" ? "amber" : m.state === "sleeping" ? "grey" : "green"}`} />
              <div className="row-text">
                <div className="row-label ellipsis">{m.id}</div>
                <div className="row-sub">
                  {gpuText(m)} · {m.state === "loading" ? "loading…" : m.state}
                </div>
              </div>
              {m.state === "loading" ? (
                <button className="btn muted" disabled>
                  Loading…
                </button>
              ) : (
                <ActionButton ai={ai} id={`unload:${m.id}`} label="Unload" tone="danger" onTap={() => act("unload", m.id, true)} />
              )}
            </div>
          ))
        )}
        <label htmlFor="model-select" className="switch-label">
          SWITCH TO
        </label>
        <div className="switch">
          <select id="model-select" value={selected} disabled={disabled} onChange={(e) => setPicked(e.target.value)}>
            {free.map((m) => (
              <option key={m.id} value={m.id}>
                {modelLabel(m)}
              </option>
            ))}
          </select>
          <ActionButton
            ai={ai}
            id={`load:${selected}`}
            label="Load"
            tone={needsTwoTaps("load", status.models) ? "danger" : "action"}
            disabled={disabled}
            onTap={() => act("load", selected, needsTwoTaps("load", status.models))}
          />
        </div>
      </div>
      <ErrorLine ai={ai} card={card} />
    </div>
  );
}

function Services({ ai, services, burst }: { ai: AiControls; services: Service[]; burst: () => void }) {
  const card = "services";
  const act = (verb: "start" | "stop", unit: string, twoTaps: boolean) =>
    ai.tap(`${verb}:${unit}`, card, twoTaps, async () => outcome(await postLab(`/api/lab/ai/services/${encodeURIComponent(unit)}/${verb}`, {})), burst);

  return (
    <div>
      <div className="hud services">
        {services.map((s) => {
          const stops = startStops(s, services);
          const startTwoTaps = needsTwoTaps("start", null) || stops.length > 0;
          // While a Start that stops another app waits for its second tap, the row says what stops.
          const warn = stops.length > 0 && ai.armedId === `start:${s.id}`;
          const line = warn ? { text: `STOPS ${stops.map((o) => o.label).join(", ")}`, tone: "red" } : serviceLine(s);
          return (
            <div className="row svc" key={s.id}>
              <span className={`diamond ${line.tone}`} />
              <div className="row-text">
                <div className="row-label">{s.label}</div>
                <div className={`row-sub ${line.tone === "red" ? "red" : ""}`}>{line.text}</div>
              </div>
              {s.state === "active" && s.url && (
                <a className="btn action open" href={s.url} target="_blank" rel="noreferrer">
                  Open
                </a>
              )}
              {s.state === "active" && <ActionButton ai={ai} id={`stop:${s.id}`} label="Stop" tone="danger" onTap={() => act("stop", s.id, needsTwoTaps("stop", null))} />}
              {(s.state === "inactive" || s.state === "failed") && (
                <ActionButton ai={ai} id={`start:${s.id}`} label="Start" tone={startTwoTaps ? "danger" : "action"} onTap={() => act("start", s.id, startTwoTaps)} />
              )}
              {s.state === "activating" && (
                <button className="btn muted" disabled>
                  Starting…
                </button>
              )}
              {s.state === "deactivating" && (
                <button className="btn muted" disabled>
                  Stopping…
                </button>
              )}
            </div>
          );
        })}
      </div>
      <ErrorLine ai={ai} card={card} />
    </div>
  );
}
