import { formatError } from "./errors";

/** Polished copy for the overlay — raw details stay in logs / debug panel. */
export function toUserFacingError(err: unknown): string {
  const raw = formatError(err).toLowerCase();

  if (
    raw.includes("screen recording") ||
    raw.includes("screencapture") ||
    raw.includes("tccutil")
  ) {
    return "Screen Recording isn't active for this Swify build. Launch the release Swify.app from target/release/bundle/macos (not tauri dev), enable it in System Settings, then quit Swify (⌘Q) and reopen. After a rebuild, toggle Screen Recording off and on if it still fails.";
  }

  if (
    raw.includes("capture") ||
    raw.includes("screen") ||
    raw.includes("permission") ||
    raw.includes("xcap")
  ) {
    return "I couldn't see the screen clearly. Let me try again.";
  }

  if (
    raw.includes("connect") ||
    raw.includes("network") ||
    raw.includes("fetch") ||
    raw.includes("websocket") ||
    raw.includes("backend")
  ) {
    return "I'm having trouble connecting. Make sure Swify is running, then try again.";
  }

  if (raw.includes("verification")) {
    return "That didn't look quite right. Try the step once more.";
  }

  if (raw.includes("please describe") || raw.includes("empty")) {
    return "Tell me what you'd like to learn — even a short phrase works.";
  }

  return "Something went wrong. Let me try again.";
}

export function userFacingErrorFromMessage(message: string): string {
  return toUserFacingError(new Error(message));
}
