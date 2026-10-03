import { useCallback, useEffect, useState } from "react";
import { fetchStatus, postAction, type ActionType } from "./api";
import MachineCard, { type Machine } from "./MachineCard";

// Maskiner vises i denne rækkefølge. Nøgle matcher backend API.
const MACHINES: Machine[] = [
  { key: "p53", name: "P53", ip: "192.168.0.199" },
  { key: "bs", name: "Battlestation", ip: "192.168.0.168" },
];

const POLL_MS = 7000;

export default function App() {
  const [online, setOnline] = useState<Record<string, boolean | null>>({});
  const [updated, setUpdated] = useState("opdaterer…");

  const poll = useCallback(async () => {
    try {
      const data = await fetchStatus();
      const next: Record<string, boolean | null> = {};
      for (const m of MACHINES) next[m.key] = data[m.key] ? data[m.key].online : null;
      setOnline(next);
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
      <main className="grid">
        {MACHINES.map((m) => (
          <MachineCard key={m.key} machine={m} online={online[m.key] ?? null} onAction={onAction} />
        ))}
      </main>
      <footer>Tailscale only · poller hvert 7. sek</footer>
    </>
  );
}
