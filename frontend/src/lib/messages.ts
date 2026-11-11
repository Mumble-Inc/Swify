import { ApiError } from "../api/client";

/**
 * User-facing copy for client-side failures.
 *
 * Nothing here exposes a status code, an exception name, or an internal identifier.
 * Every message names what happened and what the user can do.
 */

export function startupProblem(error: unknown): string {
  if (error instanceof ApiError && error.detail === "stale_backend") {
    return (
      "Swify is running an outdated tutoring service (often a leftover dev server on port 18765). " +
      "Quit Swify, run “pkill -f uvicorn” in Terminal if needed, then reopen Swify from the latest app bundle."
    );
  }
  if (error instanceof ApiError && error.status === 0) {
    return (
      "I couldn't start the Swify service on this Mac. " +
      "Quit and reopen Swify to try again."
    );
  }
  if (error instanceof ApiError) {
    return "Swify didn't start up correctly. Quit and reopen it to try again.";
  }
  return "Swify couldn't start. Quit and reopen it to try again.";
}

const CAPTURE: Record<string, string> = {
  permission_not_requested:
    "Swify needs permission to read the screen. Allow Screen Recording when macOS asks.",
  permission_denied:
    "Screen Recording is turned off for Swify. Enable it in System Settings → Privacy & Security → Screen Recording, then quit and reopen Swify.",
  no_display: "I couldn't find a display to read. Reconnect your monitor and try again.",
  failed: "Reading the screen didn't work that time. Try again in a moment.",
};

export function captureFailureMessage(status: string): string {
  return CAPTURE[status] ?? CAPTURE.failed;
}
