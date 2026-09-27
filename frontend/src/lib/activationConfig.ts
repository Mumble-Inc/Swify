/**
 * Global activation shortcut for Swify (single source of truth).
 *
 * Tauri global-shortcut format: https://v2.tauri.app/plugin/global-shortcut/
 * Change ACTIVATION_SHORTCUT here only — do not duplicate the chord elsewhere.
 */
export const ACTIVATION_SHORTCUT = "Command+Shift+Space";

/** Global shortcut to mark the current guided step complete (only while a task is active). */
export const STEP_COMPLETE_SHORTCUT = "Space";

/** Dev/test shortcut for screen capture preview. */
export const CAPTURE_TEST_SHORTCUT = "F8";

export const ACTIVATION_HINT =
  "Press ⌘⇧Space to tell Swify what you want to do";
