import { invoke, isTauri } from "@tauri-apps/api/core";

import { ScreenCaptureMeta } from "../api/types";
import { captureMonitor } from "./capture";
import { patchGuideDiagnostics } from "./guideDiagnostics";

export type TaskFrameCapture = {
  frameRef: string;
  screen: ScreenCaptureMeta;
};

/**
 * Hide overlay, capture primary monitor, persist PNG for the Python backend.
 * Returns null in browser dev (no local frames directory).
 */
export async function captureTaskFrame(): Promise<TaskFrameCapture | null> {
  if (!isTauri()) {
    return null;
  }

  const shot = await captureMonitor();
  patchGuideDiagnostics({
    lastCapturePreviewBase64: shot.png_base64,
  });

  const framesDir = import.meta.env.VITE_SWIFY_FRAMES_DIR as string | undefined;
  const frameRef = await invoke<string>("persist_capture_png", {
    pngBase64: shot.png_base64,
    framesDir: framesDir?.trim() ? framesDir.trim() : null,
  });

  const screen: ScreenCaptureMeta = {
    frame_ref: frameRef,
    display_width: shot.width,
    display_height: shot.height,
    scale_factor: shot.scale_factor,
    coordinate_space: "virtual_screen_primary",
    capture_origin_x: shot.x,
    capture_origin_y: shot.y,
  };

  patchGuideDiagnostics({ screen });

  return {
    frameRef,
    screen,
  };
}
