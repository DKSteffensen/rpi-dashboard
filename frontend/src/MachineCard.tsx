import { useEffect, useState, type ReactNode } from "react";
import { postAction, type ActionType, type BootMode } from "./api";
import { postGui } from "./ai/api";
import { ActionButton, outcome } from "./ai/AiPanel";
import { guiPart, guiRow, needsTwoTaps, type PiView } from "./ai/logic";
import type { AiControls } from "./ai/useAiStatus";

export type Machine = { key: string; name: string; ip: string; headless: boolean };

type Props = { machine: Machine; online: boolean; ai: AiControls; pi: PiView; burst: () => void };

// How long a card waits for the poller to report the new state after a successful
// wake/shutdown before it gives up and shows an error line.
const WAIT_MS = 180_000;

// The state a machine is heading for after an accepted wake/shutdown.
type Target = { online: boolean; headless: boolean };

export default function MachineCard({ machine, online, ai, pi, burst }: Props) {
  const card = `machine:${machine.key}`;
  // The state the machine is heading for after an accepted wake/shutdown, until the
  // poller reports it. UI-only: the shown ONLINE/OFFLINE still comes from the backend.
  const [target, setTarget] = useState<Target | null>(null);

  useEffect(() => {
    if (target !== null && online === target.online) setTarget(null);
  }, [online, target]);

  useEffect(() => {
    if (target === null) return;
    const id = setTimeout(() => {
      setTarget(null);
      ai.fail(card, "No response after 3 min");
    }, WAIT_MS);
    return () => clearTimeout(id);
  }, [target, card, ai.fail]);

  const waiting = target !== null && online !== target.online;

  const act = (type: ActionType, mode?: BootMode) =>
    ai.tap(
      mode === "headless" ? `wake_headless:${machine.key}` : `${type}:${machine.key}`,
      card,
      needsTwoTaps(type === "shutdown" ? "shutdown" : mode === "headless" ? "poweron_headless" : "poweron", null),
      async () => {
        const r = await postAction(type, machine.key, mode);
        if (r.ok) setTarget({ online: type === "wake", headless: mode === "headless" });
        return r.ok ? { ok: true } : { ok: false, text: `failed: ${r.error || "unknown"}` };
      },
      burst, // poll fast until the machine has changed state
    );

  const gui = (verb: "start" | "stop") =>
    ai.tap(
      `gui${verb}:${machine.key}`,
      card,
      needsTwoTaps(verb === "stop" ? "guistop" : "guistart", null),
      async () => outcome(await postGui(verb)),
      burst,
    );

  // Desktop part (v0.3 Artifact 3 D): only while not waiting and online.
  const part = !waiting && online ? guiPart(machine.headless, pi, ai.lab) : null;
  const row = part !== null && part !== "unknown" ? guiRow(part) : null;

  let stateText: string;
  let stateTone: string;
  if (waiting) {
    stateText = target.online ? (target.headless ? "STARTING HEADLESS" : "STARTING") : "SHUTTING DOWN";
    stateTone = "amber";
  } else if (online) {
    stateText = row ? row.line : "ONLINE";
    stateTone = row ? row.tone : "green";
  } else {
    stateText = "OFFLINE";
    stateTone = "";
  }

  let secondary: ReactNode = null;
  if (!waiting && !online && machine.headless) {
    secondary = (
      <ActionButton
        ai={ai}
        id={`wake_headless:${machine.key}`}
        label="Headless"
        tone="action"
        className="sub"
        onTap={() => act("wake", "headless")}
      />
    );
  } else if (row) {
    const b = row.button;
    secondary =
      b.kind === "busy" ? (
        <button className="btn busy sub" disabled>
          {b.label}
        </button>
      ) : (
        <ActionButton
          ai={ai}
          id={`${b.kind}:${machine.key}`}
          label={b.label}
          tone={b.kind === "guistop" ? "danger" : "action"}
          className="sub"
          onTap={() => gui(b.kind === "guistop" ? "stop" : "start")}
        />
      );
  }

  const main = waiting ? (
    <button className="btn busy" disabled>
      {target.online ? "Starting…" : "Stopping…"}
    </button>
  ) : online ? (
    <ActionButton ai={ai} id={`shutdown:${machine.key}`} label="Shut down" tone="danger" onTap={() => act("shutdown")} />
  ) : (
    <ActionButton ai={ai} id={`wake:${machine.key}`} label="Power on" tone="action" onTap={() => act("wake")} />
  );

  return (
    <div>
      <div className="hud machine">
        <span className={`diamond big ${waiting ? "amber" : online ? "green" : "grey"}`} />
        <div className="row-text">
          <div className="machine-name">{machine.name}</div>
          <div className={`machine-state ${stateTone}`}>{stateText}</div>
        </div>
        {secondary ? (
          <div className="btn-col">
            {main}
            {secondary}
          </div>
        ) : (
          main
        )}
      </div>
      {ai.error?.card === card && <div className="err">{ai.error.text}</div>}
    </div>
  );
}
