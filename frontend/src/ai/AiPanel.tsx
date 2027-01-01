import { useState, type ReactNode } from "react";
import { postLab } from "./api";
import {
  errorText,
  gpuView,
  groupServices,
  modelDetail,
  modelLabel,
  modelPart,
  needsTwoTaps,
  panelState,
  serviceLine,
  startStops,
  type PanelState,
  type PiView,
} from "./logic";
import type { ActionResult, AiStatus, Gpu, Service } from "./types";
import type { AiControls, TapOutcome } from "./useAiStatus";

type Props = { ai: AiControls; pi: PiView; burst: () => void };

/** what is the action in plain words, as in "Failed to <what>". */
export function outcome(what: string, r: ActionResult): TapOutcome {
  return r.ok ? { ok: true } : { ok: false, text: errorText(what, r) };
}

/**
 * An action button. go is lime (start, open, power on), neutral is everything that needs two taps
 * and turns red only while armed. bare drops the frame at rest (the Start buttons in the list).
 */
export function ActionButton(props: {
  ai: AiControls;
  id: string;
  label: string;
  tone: "go" | "neutral";
  bare?: boolean;
  disabled?: boolean;
  onTap: () => void;
}) {
  const { ai, id } = props;
  const pending = ai.pending.has(id);
  const armed = ai.armedId === id;
  const cls = pending ? "busy" : armed ? "armed" : `${props.tone}${props.bare ? " bare" : ""}`;
  return (
    <button className={`btn ${cls}`} disabled={props.disabled || pending} onClick={props.onTap}>
      {pending ? "Working…" : armed ? "Confirm" : props.label}
    </button>
  );
}

export function BusyButton({ label }: { label: string }) {
  return (
    <button className="btn busy" disabled>
      {label}
    </button>
  );
}

/** The last failed action, if it belongs to this row or part. */
export function ErrorText({ ai, card }: { ai: AiControls; card: string }) {
  return ai.error?.card === card ? (
    <div className="error" role="alert">
      {ai.error.text}
    </div>
  ) : null;
}

const NOTICES: Record<Exclude<PanelState, "PANEL">, { title: string; text: string; wait?: boolean }> = {
  CHECKING: { title: "Checking", text: "Waiting for status." },
  OFFLINE: { title: "Battlestation is off", text: "Power it on under Machines to use the AI tools." },
  LAB_UNREACHABLE: { title: "Lab unreachable", text: "Can't reach the lab service on P53. Retrying.", wait: true },
  NOT_READY: { title: "Not ready", text: "Battlestation is on but not answering yet. Retrying.", wait: true },
};

export default function AiPanel({ ai, pi, burst }: Props) {
  const state = panelState(pi, ai.lab);
  let content: ReactNode;
  if (state === "PANEL" && ai.lab.kind === "ok") {
    content = <Parts ai={ai} status={ai.lab.status} burst={burst} />;
  } else {
    const n = NOTICES[state === "PANEL" ? "CHECKING" : state];
    content = (
      <div className="part note">
        <div className={`name ${n.wait ? "wait" : ""}`}>{n.title}</div>
        <div className="muted">{n.text}</div>
      </div>
    );
  }
  return (
    <section className="ai">
      <h2>
        AI core <span className="muted">on Battlestation</span>
      </h2>
      <div className={`panel ${state === "PANEL" ? "ai-grid" : ""}`}>{content}</div>
    </section>
  );
}

function Parts({ ai, status, burst }: { ai: AiControls; status: AiStatus; burst: () => void }) {
  return (
    <>
      {status.gpus.length > 0 && (
        <div className="part gpus">
          {status.gpus.map((g) => (
            <GpuRow key={g.key} gpu={g} services={status.services} />
          ))}
        </div>
      )}
      <ModelRows ai={ai} status={status} burst={burst} />
      <Services ai={ai} services={status.services} burst={burst} />
    </>
  );
}

function GpuRow({ gpu, services }: { gpu: Gpu; services: Service[] }) {
  const v = gpuView(gpu, services);
  return (
    <div>
      <div className="gpu-head">
        <span className="name">{gpu.name}</span>
        <span className={v.idle ? "muted" : ""}>{v.text}</span>
      </div>
      <div className="bar">
        <div className={`bar-fill ${v.full ? "full" : ""}`} style={{ width: `${v.pct}%` }} />
      </div>
      {v.users && <div className="gpu-users muted">{v.users}</div>}
    </div>
  );
}

/** Start for one service. Shared by its row and the model part's "Start llama": same id, so same pending state. */
function StartButton(props: {
  ai: AiControls;
  service: Service;
  services: Service[];
  card: string; // where a failure shows: the place that was tapped
  label: string;
  bare?: boolean;
  burst: () => void;
}) {
  const { ai, service, card, burst } = props;
  const twoTaps = needsTwoTaps("start", null) || startStops(service, props.services).length > 0;
  return (
    <ActionButton
      ai={ai}
      id={`start:${service.id}`}
      label={props.label}
      tone={twoTaps ? "neutral" : "go"}
      bare={props.bare}
      onTap={() => ai.tap(`start:${service.id}`, card, twoTaps, () => postService("start", service.id), burst)}
    />
  );
}

async function postService(verb: "start" | "stop", unit: string): Promise<TapOutcome> {
  return outcome(verb, await postLab(`/api/lab/ai/services/${encodeURIComponent(unit)}/${verb}`, {}));
}

function ModelRows({ ai, status, burst }: { ai: AiControls; status: AiStatus; burst: () => void }) {
  const [picked, setPicked] = useState("");
  const card = "model";
  const part = modelPart(status);
  const llama = status.services.find((s) => s.id === "llama");
  const selected = part.choices.some((m) => m.id === picked) ? picked : (part.choices[0]?.id ?? "");
  const loadTwoTaps = needsTwoTaps("load", status.models);

  const act = (verb: "load" | "unload", what: string, model: string, twoTaps: boolean) =>
    ai.tap(
      `${verb}:${model}`,
      card,
      twoTaps,
      async () => outcome(what, await postLab(`/api/lab/ai/models/${verb}`, { model })),
      burst,
    );

  return (
    <div className="part model">
      {part.running.map((m) => (
        <div className="row tall" key={m.id}>
          <span className={`dot ${m.state === "loading" ? "wait" : m.state === "sleeping" ? "off" : "online"}`} />
          <div className="row-text">
            <div className="name">{m.id}</div>
            <div className={m.state === "loading" ? "wait" : "muted"}>{modelDetail(m, status.gpus)}</div>
          </div>
          {m.state === "loading" ? (
            <BusyButton label="Loading…" />
          ) : (
            <ActionButton
              ai={ai}
              id={`unload:${m.id}`}
              label="Unload"
              tone="neutral"
              onTap={() => act("unload", "unload", m.id, needsTwoTaps("unload", status.models))}
            />
          )}
        </div>
      ))}
      {part.reason !== null && (
        <div className="row tall">
          <span className={`dot ${part.tone}`} />
          <div className="row-text">
            <div className="name">No model</div>
            <div className={part.tone}>{part.reason}</div>
          </div>
          {part.startLlama && llama && (
            <StartButton ai={ai} service={llama} services={status.services} card={card} label="Start llama" burst={burst} />
          )}
        </div>
      )}
      {part.choices.length > 0 && (
        <div className="pick">
          <select
            aria-label={part.verb === "Switch" ? "Model to switch to" : "Model to load"}
            value={selected}
            disabled={part.locked}
            onChange={(e) => setPicked(e.target.value)}
          >
            {part.choices.map((m) => (
              <option key={m.id} value={m.id}>
                {modelLabel(m)}
              </option>
            ))}
          </select>
          <ActionButton
            ai={ai}
            id={`load:${selected}`}
            label={part.verb}
            tone={loadTwoTaps ? "neutral" : "go"}
            disabled={part.locked}
            onTap={() => act("load", part.verb.toLowerCase(), selected, loadTwoTaps)}
          />
        </div>
      )}
      <ErrorText ai={ai} card={card} />
    </div>
  );
}

function Services({ ai, services, burst }: { ai: AiControls; services: Service[]; burst: () => void }) {
  return (
    // Headings and rows are siblings with stable keys, so a row that changes group is moved, not rebuilt.
    <div className="part services">
      {groupServices(services).flatMap((g) => [
        <h3 key={g.title} className="muted">
          {g.title}
        </h3>,
        ...g.services.map((s) => <ServiceRow key={s.id} ai={ai} service={s} services={services} burst={burst} />),
      ])}
    </div>
  );
}

function ServiceRow({ ai, service: s, services, burst }: { ai: AiControls; service: Service; services: Service[]; burst: () => void }) {
  const card = `service:${s.id}`;
  const failed = ai.error?.card === card;
  const line = serviceLine(s);
  const stops = startStops(s, services);
  // While a Start that stops another app waits for its second tap, the row says what stops.
  const warn = stops.length > 0 && ai.armedId === `start:${s.id}`;
  const text = warn ? `Stops ${stops.map((o) => o.label).join(", ")}` : line.text;
  const tone = warn ? "error" : line.tone;
  const startable = s.state === "inactive" || s.state === "failed";
  const openable = s.state === "active" && !!s.url;
  // Open and Stop leave little room beside the name, so the error then gets its own full-width line.
  const error = <ErrorText ai={ai} card={card} />;
  return (
    <div className={`row ${failed && openable ? "error-below" : ""}`}>
      <span className={`dot ${failed && startable ? "error" : tone}`} />
      <div className="row-text">
        <div className={`name ${startable || s.state === "unknown" ? "muted" : ""}`}>{s.label}</div>
        {/* After a failed Start the error says more than the plain "Failed" state. */}
        {text && !(failed && s.state === "failed") && <div className={tone}>{text}</div>}
        {!openable && error}
      </div>
      {openable && (
        <a className="btn go" href={s.url!} target="_blank" rel="noreferrer">
          Open
        </a>
      )}
      {s.state === "active" && (
        <ActionButton
          ai={ai}
          id={`stop:${s.id}`}
          label="Stop"
          tone="neutral"
          onTap={() => ai.tap(`stop:${s.id}`, card, needsTwoTaps("stop", null), () => postService("stop", s.id), burst)}
        />
      )}
      {startable && <StartButton ai={ai} service={s} services={services} card={card} label="Start" bare burst={burst} />}
      {s.state === "activating" && <BusyButton label="Starting…" />}
      {s.state === "deactivating" && <BusyButton label="Stopping…" />}
      {openable && error}
    </div>
  );
}
