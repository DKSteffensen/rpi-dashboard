import { useCallback, useEffect, useRef, useState } from "react";
import { fetchStatus, type Status } from "./api";
import { fetchLabStatus } from "./ai/api";
import type { LabView, PiView } from "./ai/logic";
import type { Freshness } from "./Footer";

const POLL_MS = 5000; // normal interval
const BURST_POLL_MS = 2000; // after an action, matching the backend's burst
const BURST_MS = 90_000; // how long the faster interval lasts

export type PiState = "updating" | "ok" | "error";

/**
 * Polls /api/status (Pi) and /api/lab/ai/status (lab) with exactly one timer.
 *
 * Each tick fetches both in parallel and handles each result on its own: a slow or
 * failing lab never delays or breaks the Pi's state (both fetches have an 8 s timeout).
 * All mutable state lives in the effect closure (not React state), so re-renders
 * can't create timers. Every path that arms a timer goes through schedule(), which
 * clears the previous one first, and inFlight prevents overlapping requests.
 * The lab result is handed to onLab (useAiStatus owns the lab state).
 */
export function usePolling(onLab: (lab: LabView) => void) {
  const [status, setStatus] = useState<Status | null>(null);
  const [piState, setPiState] = useState<PiState>("updating");
  const [freshness, setFreshness] = useState<Freshness>(null);
  const burstRef = useRef<() => void>(() => {});
  const onLabRef = useRef(onLab);
  onLabRef.current = onLab;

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
        const [pi, lab] = await Promise.allSettled([fetchStatus(), fetchLabStatus()]);
        if (stopped) return;
        if (pi.status === "fulfilled") {
          const { status: data, serverTime } = pi.value;
          setStatus(data);
          setPiState("ok");
          const checked = Object.values(data).map((m) => m.checked_at);
          if (checked.length > 0) {
            // Server clock vs server stamp; the browser clock is only a fallback.
            const now = serverTime ?? Date.now() / 1000;
            setFreshness({ ageAtFetch: Math.max(0, now - Math.max(...checked)), stamp: performance.now() });
          }
        } else {
          setPiState("error");
        }
        // fetchLabStatus never rejects; the fallback only keeps the types honest.
        onLabRef.current(lab.status === "fulfilled" ? lab.value : { kind: "error" });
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

  // PiView for the AI section: unknown before the first answer, error after a failed fetch.
  const pi: PiView =
    piState === "error"
      ? { kind: "error" }
      : status === null
        ? { kind: "unknown" }
        : { kind: "ok", bsOnline: status.bs?.online === true };

  return { status, piState, pi, freshness, burst };
}
