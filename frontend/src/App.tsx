import { postAction, type ActionType } from "./api";
import Footer from "./Footer";
import MachineCard, { type Machine } from "./MachineCard";
import { usePolling } from "./usePolling";

export default function App() {
  // status is null until the first response: the machine list comes from the backend.
  const { status, updated, freshness, burst } = usePolling();

  async function onAction(type: ActionType, machine: Machine) {
    if (type === "shutdown" && !confirm(`Luk ${machine.name} ned?`)) return;
    try {
      const data = await postAction(type, machine.key);
      if (data.ok) burst(); // poll fast until the machine has changed state
      else alert(`Fejl: ${data.error || "ukendt"}`);
    } catch {
      alert("Kunne ikke nå backend");
    }
  }

  return (
    <>
      <header>
        <h1>dakrist dashboard</h1>
        <p>{updated}</p>
      </header>
      {status === null ? (
        <p className="placeholder">Henter maskiner…</p>
      ) : (
        <main className="grid">
          {Object.entries(status).map(([key, m]) => (
            <MachineCard
              key={key}
              machine={{ key, name: m.name, ip: m.ip }}
              online={m.online}
              onAction={onAction}
            />
          ))}
        </main>
      )}
      <Footer freshness={freshness} />
    </>
  );
}
