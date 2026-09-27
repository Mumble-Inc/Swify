import { isTauri } from "@tauri-apps/api/core";
import { register, unregister } from "@tauri-apps/plugin-global-shortcut";
import { ACTIVATION_HOLD_MS, ACTIVATION_SHORTCUT } from "./activationConfig";

export type ActivationCallback = () => void;

/**
 * Fires `onActivate` after the activation chord is held for ACTIVATION_HOLD_MS.
 * Releases before the hold duration completes are ignored.
 */
export async function bindActivationHold(onActivate: ActivationCallback): Promise<() => void> {
  if (isTauri()) {
    return bindTauriActivation(onActivate);
  }
  return bindBrowserActivation(onActivate);
}

async function bindTauriActivation(onActivate: ActivationCallback): Promise<() => void> {
  let holdTimer: ReturnType<typeof setTimeout> | null = null;
  let chordHeld = false;

  const clearHold = () => {
    if (holdTimer) {
      clearTimeout(holdTimer);
      holdTimer = null;
    }
  };

  await register(ACTIVATION_SHORTCUT, (event) => {
    if (event.state === "Pressed") {
      if (chordHeld) return;
      chordHeld = true;
      clearHold();
      holdTimer = setTimeout(() => {
        holdTimer = null;
        chordHeld = false;
        onActivate();
      }, ACTIVATION_HOLD_MS);
      return;
    }

    chordHeld = false;
    clearHold();
  });

  return () => {
    clearHold();
    void unregister(ACTIVATION_SHORTCUT).catch(() => undefined);
  };
}

function bindBrowserActivation(onActivate: ActivationCallback): Promise<() => void> {
  let holdTimer: ReturnType<typeof setTimeout> | null = null;
  const keys = new Set<string>();

  const chordActive = () => keys.has("Control") && keys.has("Shift") && keys.has("KeyW");

  const clearHold = () => {
    if (holdTimer) {
      clearTimeout(holdTimer);
      holdTimer = null;
    }
  };

  const syncHold = () => {
    clearHold();
    if (!chordActive()) return;
    holdTimer = setTimeout(() => {
      holdTimer = null;
      keys.clear();
      onActivate();
    }, ACTIVATION_HOLD_MS);
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === "Control" || event.ctrlKey) keys.add("Control");
    if (event.key === "Shift" || event.shiftKey) keys.add("Shift");
    if (event.code === "KeyW") keys.add("KeyW");
    syncHold();
  };

  const onKeyUp = (event: KeyboardEvent) => {
    if (event.key === "Control" || !event.ctrlKey) keys.delete("Control");
    if (event.key === "Shift" || !event.shiftKey) keys.delete("Shift");
    if (event.code === "KeyW") keys.delete("KeyW");
    clearHold();
  };

  window.addEventListener("keydown", onKeyDown);
  window.addEventListener("keyup", onKeyUp);

  return Promise.resolve(() => {
    clearHold();
    window.removeEventListener("keydown", onKeyDown);
    window.removeEventListener("keyup", onKeyUp);
  });
}
