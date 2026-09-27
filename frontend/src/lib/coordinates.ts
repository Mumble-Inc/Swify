import type { ScreenCaptureMeta, TargetBounds } from "../api/types";
import type { CssRect } from "./overlayWindow";

/**
 * Coordinate pipeline (primary monitor MVP):
 *
 * 1. xcap PNG pixels (physical, monitor-local origin) — same as capture width/height.
 * 2. VLM / heuristic element bounds — screenshot pixel space (physical).
 * 3. Deterministic fallback — legacy logical coords; backend scales by scale_factor when needed.
 * 4. GuidanceInstruction.target — primary capture physical pixels.
 * 5. Overlay window — Tauri logical CSS pixels covering the primary monitor.
 * 6. CSS highlight — target_physical / scale_factor (window origin aligned to primary monitor).
 */
export type OverlayCoordinateContext = {
  coordinateSpace: string;
  scaleFactor: number;
  captureWidth: number;
  captureHeight: number;
};

export function buildOverlayContext(
  screen: ScreenCaptureMeta | null,
  scaleFactor: number,
  logicalWidth: number,
  logicalHeight: number,
): OverlayCoordinateContext {
  const captureWidth = screen?.display_width ?? Math.round(logicalWidth * scaleFactor);
  const captureHeight = screen?.display_height ?? Math.round(logicalHeight * scaleFactor);
  return {
    coordinateSpace: screen?.coordinate_space ?? "virtual_screen_primary",
    scaleFactor: screen?.scale_factor ?? scaleFactor,
    captureWidth,
    captureHeight,
  };
}

/** Map backend target (capture physical pixels) → overlay CSS logical pixels. */
export function backendTargetToOverlayCss(
  target: TargetBounds,
  ctx: OverlayCoordinateContext,
): CssRect {
  const scale = ctx.scaleFactor > 0 ? ctx.scaleFactor : 1;
  if (ctx.coordinateSpace === "virtual_screen_primary") {
    return {
      x: target.x / scale,
      y: target.y / scale,
      width: target.width / scale,
      height: target.height / scale,
    };
  }
  return { ...target };
}

export type InstructionPlacement = {
  top: number;
  left: number;
  right: number;
  maxWidth: number;
  placement: "above" | "below" | "top-band";
};

const INSTRUCTION_GAP = 12;

/** Keep instruction card inside the overlay; reserve bottom band for macOS Dock. */
export function placeInstructionNearTarget(
  target: CssRect | null,
  viewport: { width: number; height: number },
  cardHeight: number,
): InstructionPlacement {
  const sidePad = 16;
  const dockReserve = Math.max(48, viewport.height * 0.08);
  const maxBottom = viewport.height - dockReserve;

  if (!target) {
    return {
      top: sidePad,
      left: sidePad,
      right: sidePad,
      maxWidth: viewport.width - sidePad * 2,
      placement: "top-band",
    };
  }

  const belowTop = target.y + target.height + INSTRUCTION_GAP;
  const aboveTop = target.y - cardHeight - INSTRUCTION_GAP;

  if (belowTop + cardHeight <= maxBottom) {
    return {
      top: belowTop,
      left: sidePad,
      right: sidePad,
      maxWidth: viewport.width - sidePad * 2,
      placement: "below",
    };
  }

  if (aboveTop >= sidePad) {
    return {
      top: aboveTop,
      left: sidePad,
      right: sidePad,
      maxWidth: viewport.width - sidePad * 2,
      placement: "above",
    };
  }

  const clampedBelow = Math.min(belowTop, maxBottom - cardHeight);
  if (clampedBelow >= sidePad) {
    return {
      top: clampedBelow,
      left: sidePad,
      right: sidePad,
      maxWidth: viewport.width - sidePad * 2,
      placement: "below",
    };
  }

  return {
    top: sidePad,
    left: sidePad,
    right: sidePad,
    maxWidth: viewport.width - sidePad * 2,
    placement: "top-band",
  };
}
