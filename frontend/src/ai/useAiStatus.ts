import { useCallback, useEffect, useRef, useState } from "react";
import { tapArm, type Arm, type LabView } from "./logic";

/** Outcome of an action, as the UI shows it: text is a plain sentence (errorText) for a failure. */
export type TapOutcome = { ok: true } | { ok: false; text: string };

/**
 * Lab state for the AI section plus the UI-only interaction state shared by every
 * action button on the page (machines included): the armed button, pending requests
 * and the one failed-action line. The polling timer lives in usePolling, which
 * hands each lab result to receive().
 */
export function useAiStatus() {
  const [lab, setLab] = useState<LabView>({ kind: "unknown" });
  const [arm, setArmState] = useState<Arm>(null);
  const armRef = useRef<Arm>(null);
  const [pending, setPending] = useState<ReadonlySet<string>>(new Set());
  const pendingRef = useRef(new Set<string>());
  const [error, setError] = useState<{ card: string; text: string } | null>(null);

  const setArm = (a: Arm) => {
    armRef.current = a;
    setArmState(a);
  };

  // Disarm when the 5 s run out, so the button stops reading "Confirm".
  useEffect(() => {
    if (arm === null) return;
    const id = setTimeout(() => {
      if (armRef.current === arm) setArm(null);
    }, Math.max(0, arm.until - Date.now()));
    return () => clearTimeout(id);
  }, [arm]);

  const receive = useCallback((v: LabView) => setLab(v), []);

  /**
   * A tap on an action button. id identifies the button, card the row or part its error
   * shows in: "machine:<key>", "service:<unit>" or "model". Two-tap buttons run on the second tap within ARM_MS; any tap clears the
   * error line, and tapping another button disarms the armed one.
   */
  const tap = useCallback(
    (id: string, card: string, twoTaps: boolean, run: () => Promise<TapOutcome>, onOk: () => void) => {
      setError(null);
      if (pendingRef.current.has(id)) return;
      if (twoTaps) {
        const r = tapArm(armRef.current, id, Date.now());
        setArm(r.arm);
        if (!r.run) return;
      } else {
        setArm(null);
      }
      pendingRef.current.add(id);
      setPending(new Set(pendingRef.current));
      void run().then((out) => {
        pendingRef.current.delete(id);
        setPending(new Set(pendingRef.current));
        if (out.ok) onOk();
        else setError({ card, text: out.text });
      });
    },
    [],
  );

  /** Show a failed-action line in a part without a tap (e.g. a wait that ran out). */
  const fail = useCallback((card: string, text: string) => setError({ card, text }), []);

  const armedId = arm !== null && Date.now() < arm.until ? arm.id : null;

  return { lab, receive, armedId, pending, error, tap, fail };
}

export type AiControls = ReturnType<typeof useAiStatus>;
