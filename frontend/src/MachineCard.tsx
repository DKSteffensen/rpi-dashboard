import type { ActionType } from "./api";

export type Machine = { key: string; name: string; ip: string };

type Props = {
  machine: Machine;
  online: boolean | null;
  onAction: (type: ActionType, machine: Machine) => void;
};

export default function MachineCard({ machine, online, onAction }: Props) {
  const cls = online === true ? "online" : online === false ? "offline" : "unknown";
  const label = online === true ? "Online" : online === false ? "Offline" : "Ukendt";
  return (
    <div className="card">
      <div className="card-head">
        <h2>{machine.name}</h2>
        <span className={`status ${cls}`}>
          <span className="dot"></span>
          {label}
        </span>
      </div>
      <div className="actions">
        <button className="wake" onClick={() => onAction("wake", machine)}>
          Wake
        </button>
        <button
          className="shutdown"
          disabled={online !== true}
          onClick={() => onAction("shutdown", machine)}
        >
          Shutdown
        </button>
      </div>
      <div className="ip">{machine.ip}</div>
    </div>
  );
}
