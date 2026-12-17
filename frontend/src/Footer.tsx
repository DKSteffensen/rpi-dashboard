import { useEffect, useState } from "react";
import { fetchCommit } from "./api";

/** Age of the newest checked_at, measured on the server's clock when it was fetched. */
export type Freshness = { ageAtFetch: number; stamp: number } | null;

const STALE_AFTER_S = 60;

/** Seconds since the Pi's newest check, counting up locally between polls. */
export function ageSeconds(freshness: Freshness): number | null {
  if (freshness === null) return null;
  return Math.max(0, Math.floor(freshness.ageAtFetch + (performance.now() - freshness.stamp) / 1000));
}

export default function Footer({ freshness }: { freshness: Freshness }) {
  const [commit, setCommit] = useState<string | null>(null);
  useEffect(() => {
    fetchCommit().then(setCommit);
  }, []);

  // Stale is decided on the server-side age only, so a backgrounded tab doesn't flash
  // the warning before its first fetch lands. An unreachable backend shows in the header.
  const stale = freshness !== null && freshness.ageAtFetch > STALE_AFTER_S;

  return (
    <footer className="foot">
      TAILSCALE ONLY
      {commit && (
        <>
          {" · BUILD "}
          <span className="commit" title={commit}>
            {commit.slice(0, 7)}
          </span>
        </>
      )}
      {stale && <div className="stale">⚠ Status hasn't updated for over 1 min; the poller may not be running</div>}
    </footer>
  );
}
