import { useCallback, useEffect, useRef, useState } from "react";
import { fetchStatus, type Status } from "./api";
import type { Freshness } from "./Footer";

const POLL_MS = 5000; // normal interval
const BURST_POLL_MS = 2000; // after a wake/shutdown, matching the backend's burst
const BURST_MS = 90_000; // how long the faster interval lasts

/**
 * Polls /api/status with exactly one timer.
 *
 * All mutable state lives in the effect closure (not React state), so re-renders
 * can't create timers. Every path that arms a timer goes through schedule(), which
 * clears the previous one first, and inFlight prevents overlapping requests.
 */
export function usePolling() {
  const [status, setStatus] = useState<Status | null>(null);
  const [updated, setUpdated] = useState("opdaterer…");
  const [freshness, setFreshness] = useState<Freshness>(null);
  const burstRef = useRef<() => void>(() => {});

  useEffect(() => {
    let timer: number | undefined;
    let inFlight = false;
    let stopped = false; // set by cleanup (unmount or StrictMode's second mount)
    let burstUntil = 0; // performance.now() deadline of the fast interval

    function schedule() {
      clearTimeout(timer);
      timer = undefined;
      if (stopped || document.hidden) return;
      timer = window.setTimeout(tick, performance.now() < burstUntil ? BURST_POLL_MS : POLL_MS);
    }

    async function tick() {
      clearTimeout(timer);
      timer = undefined;
      // A request already running will call schedule() when it finishes.
      if (inFlight || stopped) return;
      inFlight = true;
      try {
        const { status: data, serverTime } = await fetchStatus();
        if (!stopped) {
          setStatus(data);
          setUpdated("opdateret " + new Date().toLocaleTimeString("da-DK"));
          const checked = Object.values(data).map((m) => m.checked_at);
          if (checked.length > 0) {
            // Server clock vs server stamp; the browser clock is only a fallback.
            const now = serverTime ?? Date.now() / 1000;
            setFreshness({ ageAtFetch: Math.max(0, now - Math.max(...checked)), stamp: performance.now() });
          }
        }
      } catch {
        if (!stopped) setUpdated("kunne ikke nå backend");
      } finally {
        inFlight = false;
        schedule();
      }
    }

    function onVisibilityChange() {
      if (document.hidden) {
        clearTimeout(timer);
        timer = undefined;
      } else {
        void tick(); // refresh right away; tick() re-arms the timer
      }
    }

    // A new action restarts the 90 s window and polls immediately.
    burstRef.current = () => {
      burstUntil = performance.now() + BURST_MS;
      void tick();
    };

    document.addEventListener("visibilitychange", onVisibilityChange);
    void tick();

    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, []);

  const burst = useCallback(() => burstRef.current(), []);

  return { status, updated, freshness, burst };
}
