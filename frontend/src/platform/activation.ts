import {
  isRegistered,
  register,
  unregister,
} from "@tauri-apps/plugin-global-shortcut";

import { isDesktop, showCommandBar } from "./tauri";

/** ⌘⇧Space opens the command bar. */
export const ACTIVATION_SHORTCUT = "CommandOrControl+Shift+Space";

/**
 * Registers the activation shortcut.
 *
 * Reclaims the accelerator if a previous run of Swify left it registered, which
 * otherwise makes the shortcut silently dead until the machine is restarted.
 *
 * Throws when registration fails. The caller surfaces it, because a Swify whose
 * shortcut did not bind has no way in at all and must say so rather than look idle.
 */
export async function bindActivationShortcut(): Promise<() => void> {
  if (!isDesktop()) {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.shiftKey && event.code === "Space") {
        event.preventDefault();
        void showCommandBar();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }

  if (await isRegistered(ACTIVATION_SHORTCUT)) {
    await unregister(ACTIVATION_SHORTCUT);
  }
  await register(ACTIVATION_SHORTCUT, (event) => {
    if (event.state === "Pressed") {
      void showCommandBar();
    }
  });

  return () => {
    void unregister(ACTIVATION_SHORTCUT).catch(() => undefined);
  };
}
