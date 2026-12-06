import { useEffect, useState } from "react";
import { fetchCommit } from "./api";

/** Age of the newest checked_at, measured on the server's clock when it was fetched. */
export type Freshness = { ageAtFetch: number; stamp: number } | null;

const STALE_AFTER_S = 60;

function formatAge(seconds: number): string {
  if (seconds < 60) return `${seconds} sek`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} t`;
}

export default function Footer({ freshness }: { freshness: Freshness }) {
  // Display-only ticker: re-renders once a second so the age counts up between polls.
  const [, setTick] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const [commit, setCommit] = useState<string | null>(null);
  useEffect(() => {
    fetchCommit().then(setCommit);
  }, []);
  const commitTag = commit && (
    <>
      {" · "}
      <span className="commit" title={commit}>
        {commit.slice(0, 7)}
      </span>
    </>
  );

  if (freshness === null) return <footer>Tailscale only{commitTag}</footer>;

  const age = Math.max(0, Math.floor(freshness.ageAtFetch + (performance.now() - freshness.stamp) / 1000));
  // Stale is decided on the server-side age only, so a backgrounded tab doesn't flash
  // the warning before its first fetch lands. An unreachable backend shows in the header.
  const stale = freshness.ageAtFetch > STALE_AFTER_S;

  return (
    <footer>
      Tailscale only · Sidst tjekket for {formatAge(age)} siden{commitTag}
      {stale && (
        <div className="stale">⚠ Status er ikke opdateret i over 1 min, poller kører måske ikke</div>
      )}
    </footer>
  );
}
