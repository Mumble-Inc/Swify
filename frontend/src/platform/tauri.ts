import { invoke, isTauri } from "@tauri-apps/api/core";

import type { DisplayInfo } from "../api/types";

/**
 * The only place the frontend talks to native macOS.
 *
 * Every function is safe to call in a browser during development: the Tauri-only ones
 * report an explicit unavailable state rather than throwing, so the UI can show the
 * real reason instead of an unhandled rejection.
 */

export const isDesktop = () => isTauri();

export type PermissionState =
  | "granted"
  | "not_requested"
  | "denied"
  | "unsupported";

export type PermissionReport = {
  screen_recording: PermissionState;
  accessibility: PermissionState;
  executable: string;
};

export type AxAvailability =
  | "ok"
  | "permission_denied"
  | "no_frontmost_window"
  | "unsupported";

export type AxElement = {
  id: string;
  role: string;
  subrole: string;
  label: string;
  title: string;
  description: string;
  placeholder: string;
  value: string;
  focused: boolean;
  enabled: boolean;
  x: number;
  y: number;
  width: number;
  height: number;
  depth: number;
  in_web_area: boolean;
};

export type AxSnapshot = {
  availability: AxAvailability;
  app_name: string;
  pid: number;
  window_title: string;
  window_x: number;
  window_y: number;
  window_width: number;
  window_height: number;
  elements: AxElement[];
  elapsed_ms: number;
  truncated: boolean;
};

export type AxFocus = {
  availability: AxAvailability;
  app_name: string;
  role: string;
  subrole: string;
  label: string;
  value: string;
  x: number;
  y: number;
  width: number;
  height: number;
  window_title: string;
};

export type CaptureStatus =
  | "ok"
  | "permission_not_requested"
  | "permission_denied"
  | "no_display"
  | "failed";

export type CapturedFrame = {
  frame_id: string;
  path: string;
  width: number;
  height: number;
  scale_factor: number;
  logical_width: number;
  logical_height: number;
  origin_x: number;
  origin_y: number;
  display_id: number;
  display_name: string;
  is_primary: boolean;
  captured_at_ms: number;
};

export type CaptureResult = {
  status: CaptureStatus;
  message: string;
  frame: CapturedFrame | null;
  preview_base64: string | null;
};

const UNSUPPORTED_SNAPSHOT: AxSnapshot = {
  availability: "unsupported",
  app_name: "",
  pid: 0,
  window_title: "",
  window_x: 0,
  window_y: 0,
  window_width: 0,
  window_height: 0,
  elements: [],
  elapsed_ms: 0,
  truncated: false,
};

const UNSUPPORTED_FOCUS: AxFocus = {
  availability: "unsupported",
  app_name: "",
  role: "",
  subrole: "",
  label: "",
  value: "",
  x: 0,
  y: 0,
  width: 0,
  height: 0,
  window_title: "",
};

export async function permissionReport(): Promise<PermissionReport> {
  if (!isTauri()) {
    return {
      screen_recording: "unsupported",
      accessibility: "unsupported",
      executable: "browser",
    };
  }
  return invoke<PermissionReport>("permission_report");
}

export async function requestAccessibility(): Promise<PermissionState> {
  if (!isTauri()) return "unsupported";
  return invoke<PermissionState>("ax_request_permission");
}

export async function requestScreenRecording(): Promise<PermissionState> {
  if (!isTauri()) return "unsupported";
  return invoke<PermissionState>("request_screen_recording");
}

export async function openPrivacySettings(
  pane: "accessibility" | "screen_recording",
): Promise<void> {
  if (!isTauri()) return;
  await invoke("open_privacy_settings", { pane });
}

export async function backendUrl(): Promise<string | null> {
  if (!isTauri()) return null;
  try {
    const url = await invoke<string>("backend_url");
    return url?.trim() || null;
  } catch {
    return null;
  }
}

/** Full element tree of the lesson's target app. ~100 ms; once per guidance step. */
export async function axSnapshot(sessionId?: string | null): Promise<AxSnapshot> {
  if (!isTauri()) return UNSUPPORTED_SNAPSHOT;
  return invoke<AxSnapshot>("ax_snapshot", { sessionId: sessionId ?? null });
}

/** Focused element only. Sub-millisecond; safe to sample while waiting. */
export async function axFocus(sessionId?: string | null): Promise<AxFocus> {
  if (!isTauri()) return UNSUPPORTED_FOCUS;
  return invoke<AxFocus>("ax_focus", { sessionId: sessionId ?? null });
}

/** Bind the app captured before the command bar opened to this session. */
export async function bindLessonTarget(sessionId: string): Promise<boolean> {
  if (!isTauri()) return false;
  return invoke<boolean>("bind_lesson_target", { sessionId });
}

/** Capture the user's app after the command bar closes, then bind it to the session. */
export async function prepareLessonTarget(sessionId: string): Promise<boolean> {
  if (!isTauri()) return false;
  return invoke<boolean>("prepare_lesson_target", { sessionId });
}

/** Keep the bound app tied to this lesson so a later lesson cannot inherit it. */
export async function attachLessonTask(sessionId: string, taskId: string): Promise<boolean> {
  if (!isTauri()) return false;
  return invoke<boolean>("attach_lesson_task", { sessionId, taskId });
}

/** Drop the binding when the lesson ends. */
export async function releaseLessonTarget(
  sessionId: string,
  taskId: string | null,
): Promise<void> {
  if (!isTauri()) return;
  await invoke("release_lesson_target", { sessionId, taskId });
}

export async function captureDisplay(wantPreview = false): Promise<CaptureResult> {
  if (!isTauri()) {
    return {
      status: "failed",
      message: "screen capture requires the desktop app",
      frame: null,
      preview_base64: null,
    };
  }
  return invoke<CaptureResult>("capture_display", {
    displayId: null,
    wantPreview,
  });
}

/** Re-aligns the overlay with the display and returns its geometry. */
export async function syncOverlay(): Promise<DisplayInfo | null> {
  if (!isTauri()) return null;
  return invoke<DisplayInfo>("sync_overlay");
}

export async function hideOverlay(): Promise<void> {
  if (!isTauri()) return;
  await invoke("hide_overlay");
}

export async function showCommandBar(): Promise<void> {
  if (!isTauri()) return;
  await invoke("show_command_bar");
}

export async function hideCommandBar(): Promise<void> {
  if (!isTauri()) return;
  await invoke("hide_command_bar");
}

/** Display geometry in the browser, where there is no Tauri monitor API. */
export function browserDisplayInfo(): DisplayInfo {
  return {
    logical_x: 0,
    logical_y: 0,
    logical_width: window.innerWidth,
    logical_height: window.innerHeight,
    physical_width: Math.round(window.innerWidth * window.devicePixelRatio),
    physical_height: Math.round(window.innerHeight * window.devicePixelRatio),
    scale_factor: window.devicePixelRatio,
  };
}
