import { useEffect, useState } from "react";
import AiPanel from "./ai/AiPanel";
import { useAiStatus } from "./ai/useAiStatus";
import Footer, { ageSeconds } from "./Footer";
import MachineCard from "./MachineCard";
import { usePolling } from "./usePolling";

export default function App() {
  const ai = useAiStatus();
  // status is null until the first response: the machine list comes from the backend.
  const { status, piState, pi, freshness, burst } = usePolling(ai.receive);

  // Display-only ticker so the sync age counts up between polls.
  const [, setTick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const age = ageSeconds(freshness);
  const sync =
    piState === "error" ? "CAN'T REACH BACKEND" : age === null ? "UPDATING…" : `SYNC ${age}s AGO`;

  return (
    <div className="page">
      <header className="top">
        <h1>
          HOMELAB<span className="accent"> //</span> CTRL
        </h1>
        <span className={`sync ${piState === "error" ? "red" : ""}`}>
          <span className="sync-dot" />
          {sync}
        </span>
      </header>
      <section className="section machines">
        <h2 className="section-title">[ MACHINES ]</h2>
        {status === null ? (
          <p className="placeholder">Loading machines…</p>
        ) : (
          Object.entries(status).map(([key, m]) => (
            <MachineCard
              key={key}
              machine={{ key, name: m.name, ip: m.ip, headless: m.headless === true }}
              online={m.online}
              ai={ai}
              pi={pi}
              burst={burst}
            />
          ))
        )}
      </section>
      <AiPanel ai={ai} pi={pi} burst={burst} />
      <Footer freshness={freshness} />
    </div>
  );
}
