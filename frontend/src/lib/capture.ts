import { invoke, isTauri } from "@tauri-apps/api/core";

/** In-memory monitor capture returned by the `capture_monitor` command. */
export type MonitorCapture = {
  monitor_id: number;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  scale_factor: number;
  is_primary: boolean;
  png_base64: string;
};

/** Capture one display. Omit `monitorId` to capture the primary monitor. */
export function captureMonitor(monitorId?: number): Promise<MonitorCapture> {
  return invoke<MonitorCapture>("capture_monitor", {
    monitorId: monitorId ?? null,
  });
}

/** Short label for the status chip after a verification-time capture. */
export function verificationCaptureLabel(shot: MonitorCapture): string {
  const at = new Date().toISOString();
  return `Verify capture ${shot.width}×${shot.height} · ${at}`;
}

/**
 * Screen snapshot taken immediately before verification (overlay hidden in Rust).
 * Returns null in browser dev; does not send the frame to the backend yet.
 */
export async function captureForVerification(
  monitorId?: number,
): Promise<MonitorCapture | null> {
  if (!isTauri()) {
    console.info("[captureForVerification] skipped (not running in Tauri)");
    return null;
  }

  const shot = await captureMonitor(monitorId);
  console.info("[captureForVerification]", verificationCaptureLabel(shot));

  // TODO: attach shot.png_base64 (and monitor metadata) to verification_request when the backend accepts frames.

  return shot;
}
