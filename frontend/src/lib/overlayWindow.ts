import { LogicalPosition, LogicalSize } from "@tauri-apps/api/dpi";
import {
  availableMonitors,
  getCurrentWindow,
  primaryMonitor,
  type Monitor,
} from "@tauri-apps/api/window";
import { isTauri } from "@tauri-apps/api/core";
import type { TargetBounds } from "../api/types";

export type CssRect = {
  x: number;
  y: number;
  width: number;
  height: number;
};

/** Cover the primary display with the transparent overlay window. */
export async function configureOverlayWindow(): Promise<void> {
  const win = getCurrentWindow();
  const monitor = await primaryMonitor();
  if (monitor) {
    await coverMonitor(monitor);
  }

  await win.setDecorations(false);
  await win.setAlwaysOnTop(true);
  await win.setIgnoreCursorEvents(true);
}

/**
 * Map a backend target onto this overlay's CSS pixels.
 * Moves the overlay onto the monitor that contains the target first.
 */
export async function targetToCssRect(target: TargetBounds): Promise<CssRect> {
  if (!isTauri()) {
    return { ...target };
  }

  const monitors = await availableMonitors();
  const monitor = monitorContainingTarget(monitors, target);
  if (monitor) {
    await coverMonitor(monitor);
  }

  const win = getCurrentWindow();
  const inner = await win.innerPosition();
  const scaleFactor = monitor?.scaleFactor ?? (await win.scaleFactor());
  await win.setIgnoreCursorEvents(true);

  // TODO: confirm coordinate unit with backend, see backend/README.md
  // Assumption: target x/y/width/height are physical virtual-desktop pixels.
  return {
    x: (target.x - inner.x) / scaleFactor,
    y: (target.y - inner.y) / scaleFactor,
    width: target.width / scaleFactor,
    height: target.height / scaleFactor,
  };
}

function monitorContainingTarget(
  monitors: Monitor[],
  target: TargetBounds,
): Monitor | null {
  if (monitors.length === 0) return null;

  const centerX = target.x + target.width / 2;
  const centerY = target.y + target.height / 2;
  const containing = monitors.find((monitor) => {
    const left = monitor.position.x;
    const top = monitor.position.y;
    const right = left + monitor.size.width;
    const bottom = top + monitor.size.height;
    return centerX >= left && centerX < right && centerY >= top && centerY < bottom;
  });

  return containing ?? monitors[0];
}

async function coverMonitor(monitor: Monitor): Promise<void> {
  const win = getCurrentWindow();
  const origin = monitor.position.toLogical(monitor.scaleFactor);
  const size = monitor.size.toLogical(monitor.scaleFactor);
  await win.setPosition(new LogicalPosition(origin.x, origin.y));
  await win.setSize(new LogicalSize(size.width, size.height));
}
