import { useEffect, useState } from "react";
import { postAction, type ActionType } from "./api";
import { ActionButton } from "./ai/AiPanel";
import { needsTwoTaps } from "./ai/logic";
import type { AiControls } from "./ai/useAiStatus";

export type Machine = { key: string; name: string; ip: string };

type Props = { machine: Machine; online: boolean; ai: AiControls; burst: () => void };

// How long a card waits for the poller to report the new state after a successful
// wake/shutdown before it gives up and shows an error line.
const WAIT_MS = 180_000;

export default function MachineCard({ machine, online, ai, burst }: Props) {
  const card = `machine:${machine.key}`;
  // The state the machine is heading for after an accepted wake/shutdown, until the
  // poller reports it. UI-only: the shown ONLINE/OFFLINE still comes from the backend.
  const [target, setTarget] = useState<boolean | null>(null);

  useEffect(() => {
    if (target !== null && online === target) setTarget(null);
  }, [online, target]);

  useEffect(() => {
    if (target === null) return;
    const id = setTimeout(() => {
      setTarget(null);
      ai.fail(card, "No response after 3 min");
    }, WAIT_MS);
    return () => clearTimeout(id);
  }, [target, card, ai.fail]);

  const waiting = target !== null && online !== target;
  const act = (type: ActionType) =>
    ai.tap(
      `${type}:${machine.key}`,
      card,
      needsTwoTaps(type === "wake" ? "poweron" : "shutdown", null),
      async () => {
        const r = await postAction(type, machine.key);
        if (r.ok) setTarget(type === "wake");
        return r.ok ? { ok: true } : { ok: false, text: `failed: ${r.error || "unknown"}` };
      },
      burst, // poll fast until the machine has changed state
    );

  return (
    <div>
      <div className="hud machine">
        <span className={`diamond big ${waiting ? "amber" : online ? "green" : "grey"}`} />
        <div className="row-text">
          <div className="machine-name">{machine.name}</div>
          <div className={`machine-state ${waiting ? "amber" : online ? "green" : ""}`}>
            {waiting ? (target ? "STARTING" : "SHUTTING DOWN") : online ? "ONLINE" : "OFFLINE"}
          </div>
        </div>
        {waiting ? (
          <button className="btn busy" disabled>
            {target ? "Starting…" : "Stopping…"}
          </button>
        ) : online ? (
          <ActionButton ai={ai} id={`shutdown:${machine.key}`} label="Shut down" tone="danger" onTap={() => act("shutdown")} />
        ) : (
          <ActionButton ai={ai} id={`wake:${machine.key}`} label="Power on" tone="action" onTap={() => act("wake")} />
        )}
      </div>
      {ai.error?.card === card && <div className="err">{ai.error.text}</div>}
    </div>
  );
}
