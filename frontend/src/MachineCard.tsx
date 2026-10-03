import type { ActionType } from "./api";

export type Machine = { key: string; name: string; ip: string };

type Props = {
  machine: Machine;
  online: boolean;
  onAction: (type: ActionType, machine: Machine) => void;
};

export default function MachineCard({ machine, online, onAction }: Props) {
  return (
    <div className="card">
      <div className="card-head">
        <h2>{machine.name}</h2>
        <span className={`status ${online ? "online" : "offline"}`}>
          <span className="dot"></span>
          {online ? "Online" : "Offline"}
        </span>
      </div>
      <div className="actions">
        <button className="wake" onClick={() => onAction("wake", machine)}>
          Wake
        </button>
        <button
          className="shutdown"
          disabled={!online}
          onClick={() => onAction("shutdown", machine)}
        >
          Shutdown
        </button>
      </div>
      <div className="ip">{machine.ip}</div>
    </div>
  );
}
