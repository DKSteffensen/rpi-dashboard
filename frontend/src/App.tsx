import { useCallback, useEffect, useState } from "react";
import { fetchStatus, postAction, type ActionType, type Status } from "./api";
import MachineCard, { type Machine } from "./MachineCard";

const POLL_MS = 7000;

export default function App() {
  // null until the first response: the machine list comes from the backend.
  const [status, setStatus] = useState<Status | null>(null);
  const [updated, setUpdated] = useState("opdaterer…");

  const poll = useCallback(async () => {
    try {
      setStatus(await fetchStatus());
      setUpdated("opdateret " + new Date().toLocaleTimeString("da-DK"));
    } catch {
      setUpdated("kunne ikke nå backend");
    }
  }, []);

  useEffect(() => {
    poll();
    const id = setInterval(poll, POLL_MS);
    return () => clearInterval(id);
  }, [poll]);

  async function onAction(type: ActionType, machine: Machine) {
    if (type === "shutdown" && !confirm(`Luk ${machine.name} ned?`)) return;
    try {
      const data = await postAction(type, machine.key);
      if (!data.ok) alert(`Fejl: ${data.error || "ukendt"}`);
    } catch {
      alert("Kunne ikke nå backend");
    }
    // Hurtig refresh så status afspejler handlingen
    setTimeout(poll, 1500);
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
      <footer>Tailscale only · poller hvert 7. sek</footer>
    </>
  );
}
