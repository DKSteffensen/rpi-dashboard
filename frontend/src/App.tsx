import { useEffect, useState } from "react";
import AiPanel from "./ai/AiPanel";
import { useAiStatus } from "./ai/useAiStatus";
import Footer, { ageSeconds } from "./Footer";
import MachinePart from "./MachinePart";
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
    piState === "error" ? "Can't reach backend" : age === null ? "Updating" : `Synced ${age}s ago`;

  return (
    <div className="page">
      <header className="top">
        <h1>
          Homelab <span className="accent">//</span> Ctrl
        </h1>
        <span className={`sync ${piState === "error" ? "error" : ""}`}>{sync}</span>
      </header>
      <section className="machines">
        <h2>Machines</h2>
        <div className="panel">
          {status === null ? (
            <div className="part note muted">Loading machines</div>
          ) : (
            Object.entries(status).map(([key, m]) => (
              <MachinePart
                key={key}
                machine={{ key, name: m.name, ip: m.ip, headless: m.headless === true }}
                online={m.online}
                ai={ai}
                pi={pi}
                burst={burst}
              />
            ))
          )}
        </div>
      </section>
      <AiPanel ai={ai} pi={pi} burst={burst} />
      <Footer freshness={freshness} />
    </div>
  );
}
