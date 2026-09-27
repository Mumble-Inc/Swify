import { LogicalPosition, LogicalSize } from "@tauri-apps/api/dpi";
import {
  getCurrentWindow,
  primaryMonitor,
  type Monitor,
} from "@tauri-apps/api/window";
import { isTauri } from "@tauri-apps/api/core";
import type { ScreenCaptureMeta, TargetBounds } from "../api/types";
import {
  backendTargetToOverlayCss,
  buildOverlayContext,
  type OverlayCoordinateContext,
} from "./coordinates";

export type CssRect = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export type OverlayLayoutSnapshot = {
  monitor: {
    name: string;
    scaleFactor: number;
    physicalWidth: number;
    physicalHeight: number;
    logicalWidth: number;
    logicalHeight: number;
    physicalX: number;
    physicalY: number;
  } | null;
  window: {
    innerWidth: number;
    innerHeight: number;
    scaleFactor: number;
  };
  coordinateContext: OverlayCoordinateContext;
};

/** Cover the primary display with the transparent overlay window. */
export async function configureOverlayWindow(): Promise<void> {
  const monitor = await primaryMonitor();
  if (monitor) {
    await coverPrimaryMonitor(monitor);
  }

  const win = getCurrentWindow();
  await win.setDecorations(false);
  await win.setAlwaysOnTop(true);
  await win.setIgnoreCursorEvents(true);
}

export async function readOverlayLayout(
  screen: ScreenCaptureMeta | null,
): Promise<OverlayLayoutSnapshot> {
  const win = getCurrentWindow();
  const monitor = await primaryMonitor();
  const inner = await win.innerSize();
  const winScale = await win.scaleFactor();

  const logicalWidth = monitor
    ? monitor.size.toLogical(monitor.scaleFactor).width
    : inner.width;
  const logicalHeight = monitor
    ? monitor.size.toLogical(monitor.scaleFactor).height
    : inner.height;
  const scaleFactor = monitor?.scaleFactor ?? winScale;

  return {
    monitor: monitor
      ? {
          name: monitor.name ?? "primary",
          scaleFactor: monitor.scaleFactor,
          physicalWidth: monitor.size.width,
          physicalHeight: monitor.size.height,
          logicalWidth,
          logicalHeight,
          physicalX: monitor.position.x,
          physicalY: monitor.position.y,
        }
      : null,
    window: {
      innerWidth: inner.width,
      innerHeight: inner.height,
      scaleFactor: winScale,
    },
    coordinateContext: buildOverlayContext(
      screen,
      scaleFactor,
      logicalWidth,
      logicalHeight,
    ),
  };
}

/**
 * Map backend target (capture physical pixels, primary monitor) onto overlay CSS pixels.
 */
export async function targetToCssRect(
  target: TargetBounds,
  screen: ScreenCaptureMeta | null,
): Promise<{ rect: CssRect; layout: OverlayLayoutSnapshot }> {
  if (!isTauri()) {
    const layout = await readOverlayLayout(screen);
    return {
      rect: backendTargetToOverlayCss(target, layout.coordinateContext),
      layout,
    };
  }

  const monitor = await primaryMonitor();
  if (monitor) {
    await coverPrimaryMonitor(monitor);
  }

  const layout = await readOverlayLayout(screen);
  const win = getCurrentWindow();
  await win.setIgnoreCursorEvents(true);

  return {
    rect: backendTargetToOverlayCss(target, layout.coordinateContext),
    layout,
  };
}

async function coverPrimaryMonitor(monitor: Monitor): Promise<void> {
  const win = getCurrentWindow();
  const origin = monitor.position.toLogical(monitor.scaleFactor);
  const size = monitor.size.toLogical(monitor.scaleFactor);
  await win.setPosition(new LogicalPosition(origin.x, origin.y));
  await win.setSize(new LogicalSize(size.width, size.height));
}
