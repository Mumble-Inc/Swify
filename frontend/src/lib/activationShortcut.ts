import { isTauri } from "@tauri-apps/api/core";
import { register, unregister } from "@tauri-apps/plugin-global-shortcut";
import { ACTIVATION_SHORTCUT } from "./activationConfig";

export type ActivationCallback = () => void;

/**
 * Toggle Swify input mode when the activation chord is pressed (tap, not hold).
 */
export async function bindActivationToggle(
  onToggle: ActivationCallback,
): Promise<() => void> {
  if (isTauri()) {
    return bindTauriActivationToggle(onToggle);
  }
  return bindBrowserActivationToggle(onToggle);
}

async function bindTauriActivationToggle(
  onToggle: ActivationCallback,
): Promise<() => void> {
  await register(ACTIVATION_SHORTCUT, (event) => {
    if (event.state === "Pressed") {
      onToggle();
    }
  });

  return () => {
    void unregister(ACTIVATION_SHORTCUT).catch(() => undefined);
  };
}

function bindBrowserActivationToggle(
  onToggle: ActivationCallback,
): Promise<() => void> {
  const onKeyDown = (event: KeyboardEvent) => {
    const meta = event.metaKey || event.ctrlKey;
    if (!meta || !event.shiftKey) return;
    if (event.code !== "Space" && event.key !== " ") return;
    if (event.repeat) return;
    event.preventDefault();
    onToggle();
  };

  window.addEventListener("keydown", onKeyDown);
  return Promise.resolve(() => {
    window.removeEventListener("keydown", onKeyDown);
  });
}
