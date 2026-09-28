import { invoke, isTauri } from "@tauri-apps/api/core";
import { useEffect, useRef } from "react";

const NAV_OPEN_ADDRESS = "nav-open-address";
const NAV_ENTER_GOOGLE = "nav-enter-google";
const VERIFY_GOOGLE = "verify-google";
export const STEP_POLL_MS = 3000;

export function stepRetryHint(stepId: string | null): string {
  switch (stepId) {
    case NAV_OPEN_ADDRESS:
      return "Click Safari's address bar at the top. I'll check again in a few seconds.";
    case NAV_ENTER_GOOGLE:
      return "Type google.com in the address bar and press Enter, then wait for the check.";
    case VERIFY_GOOGLE:
      return "Open Google's homepage (google.com) so we can confirm you're on the right page.";
    case "step-1":
      return "Click the Google search box on the page, then I'll verify again.";
    case "step-2":
      return "Press Enter or click Google Search to run your query.";
    default:
      return "Complete the highlighted step and I'll check again shortly.";
  }
}

/** Lightweight signal that the user may have finished the current step (before full verify). */
export async function stepReadyForVerification(stepId: string | null): Promise<boolean> {
  if (!stepId) return false;
  if (!isTauri()) return true;

  if (stepId === NAV_OPEN_ADDRESS || stepId === NAV_ENTER_GOOGLE) {
    try {
      return await invoke<boolean>("safari_address_field_focused");
    } catch {
      return false;
    }
  }
  return true;
}

/**
 * Poll every 3s while guiding: nudge when not ready, trigger full verify when ready.
 * Space remains a manual fallback (see App.tsx shortcuts).
 */
export function usePeriodicStepVerification(
  enabled: boolean,
  taskId: string | null,
  stepId: string | null,
  onNudge: (message: string) => void,
  onTryComplete: () => void,
  canAttemptVerification: () => boolean,
): void {
  const verifyingRef = useRef(false);

  useEffect(() => {
    verifyingRef.current = false;
  }, [taskId, stepId]);

  useEffect(() => {
    if (!enabled || !stepId || !taskId) {
      return undefined;
    }

    let active = true;

    const tick = async () => {
      if (!active || verifyingRef.current) return;
      if (!canAttemptVerification()) return;
      const ready = await stepReadyForVerification(stepId);
      if (!ready) {
        onNudge(stepRetryHint(stepId));
        return;
      }
      verifyingRef.current = true;
      try {
        onTryComplete();
      } finally {
        window.setTimeout(() => {
          verifyingRef.current = false;
        }, STEP_POLL_MS);
      }
    };

    const id = window.setInterval(() => {
      void tick();
    }, STEP_POLL_MS);
    void tick();

    return () => {
      active = false;
      window.clearInterval(id);
    };
  }, [enabled, taskId, stepId, onNudge, onTryComplete, canAttemptVerification]);
}
