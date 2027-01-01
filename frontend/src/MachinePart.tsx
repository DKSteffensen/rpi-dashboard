import { useEffect, useState, type ReactNode } from "react";
import { postAction, type ActionType, type BootMode } from "./api";
import { postGui } from "./ai/api";
import { ActionButton, BusyButton, outcome, ErrorText } from "./ai/AiPanel";
import { errorText, guiPart, guiRow, needsTwoTaps, type PiView, type Tone } from "./ai/logic";
import type { AiControls } from "./ai/useAiStatus";

export type Machine = { key: string; name: string; ip: string; headless: boolean };

type Props = { machine: Machine; online: boolean; ai: AiControls; pi: PiView; burst: () => void };

// How long a machine waits for the poller to report the new state after a successful
// wake/shutdown before it gives up and shows an error line.
const WAIT_MS = 180_000;

// The state a machine is heading for after an accepted wake/shutdown.
type Target = { online: boolean; headless: boolean };

/** One machine in the Machines panel: state, buttons and its own failed-action line. */
export default function MachinePart({ machine, online, ai, pi, burst }: Props) {
  const card = `machine:${machine.key}`;
  // The state the machine is heading for after an accepted wake/shutdown, until the
  // poller reports it. UI-only: the shown Online/Offline still comes from the backend.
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
        return r.ok ? { ok: true } : { ok: false, text: errorText(type === "wake" ? "power on" : "shut down", r) };
      },
      burst, // poll fast until the machine has changed state
    );

  const gui = (verb: "start" | "stop") =>
    ai.tap(
      `gui${verb}:${machine.key}`,
      card,
      needsTwoTaps(verb === "stop" ? "guistop" : "guistart", null),
      async () => outcome(`${verb} GUI`, await postGui(verb)),
      burst,
    );

  // Desktop part (v0.3 Artifact 3 D): only while not waiting and online.
  const part = !waiting && online ? guiPart(machine.headless, pi, ai.lab) : null;
  const row = part !== null && part !== "unknown" ? guiRow(part) : null;

  let stateText: string;
  let stateTone: Tone;
  if (waiting) {
    stateText = target.online ? (target.headless ? "Starting headless" : "Starting") : "Shutting down";
    stateTone = "wait";
  } else if (online) {
    stateText = row ? row.line : "Online";
    stateTone = row ? row.tone : "online";
  } else {
    stateText = "Offline";
    stateTone = "off";
  }

  let secondary: ReactNode = null;
  if (!waiting && !online && machine.headless) {
    secondary = (
      <ActionButton
        ai={ai}
        id={`wake_headless:${machine.key}`}
        label="Headless"
        tone="go"
        onTap={() => act("wake", "headless")}
      />
    );
  } else if (row) {
    const b = row.button;
    secondary =
      b.kind === "busy" ? (
        <BusyButton label={b.label} />
      ) : (
        <ActionButton
          ai={ai}
          id={`${b.kind}:${machine.key}`}
          label={b.label}
          tone={b.kind === "guistop" ? "neutral" : "go"}
          onTap={() => gui(b.kind === "guistop" ? "stop" : "start")}
        />
      );
  }

  const main = waiting ? (
    <BusyButton label={target.online ? "Starting…" : "Stopping…"} />
  ) : online ? (
    <ActionButton ai={ai} id={`shutdown:${machine.key}`} label="Shut down" tone="neutral" onTap={() => act("shutdown")} />
  ) : (
    <ActionButton ai={ai} id={`wake:${machine.key}`} label="Power on" tone="go" onTap={() => act("wake")} />
  );

  return (
    <div className="part row machine">
      <span className={`dot ${waiting ? "wait" : online ? "online" : "off"}`} />
      <div className="row-text">
        <div className="name">{machine.name}</div>
        <div className={stateTone}>{stateText}</div>
        <ErrorText ai={ai} card={card} />
      </div>
      <div className="btn-col">
        {main}
        {secondary}
      </div>
    </div>
  );
}
