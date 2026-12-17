import { postAction, type ActionType } from "./api";
import { ActionButton } from "./ai/AiPanel";
import { needsTwoTaps } from "./ai/logic";
import type { AiControls } from "./ai/useAiStatus";

export type Machine = { key: string; name: string; ip: string };

type Props = { machine: Machine; online: boolean; ai: AiControls; burst: () => void };

export default function MachineCard({ machine, online, ai, burst }: Props) {
  const card = `machine:${machine.key}`;
  const act = (type: ActionType) =>
    ai.tap(
      `${type}:${machine.key}`,
      card,
      needsTwoTaps(type === "wake" ? "poweron" : "shutdown", null),
      async () => {
        const r = await postAction(type, machine.key);
        return r.ok ? { ok: true } : { ok: false, text: `failed: ${r.error || "unknown"}` };
      },
      burst, // poll fast until the machine has changed state
    );

  return (
    <div>
      <div className="hud machine">
        <span className={`diamond big ${online ? "green" : "grey"}`} />
        <div className="row-text">
          <div className="machine-name">{machine.name}</div>
          <div className={`machine-state ${online ? "green" : ""}`}>{online ? "ONLINE" : "OFFLINE"}</div>
        </div>
        {online ? (
          <ActionButton ai={ai} id={`shutdown:${machine.key}`} label="Shut down" tone="danger" onTap={() => act("shutdown")} />
        ) : (
          <ActionButton ai={ai} id={`wake:${machine.key}`} label="Power on" tone="action" onTap={() => act("wake")} />
        )}
      </div>
      {ai.error?.card === card && <div className="err">{ai.error.text}</div>}
    </div>
  );
}
