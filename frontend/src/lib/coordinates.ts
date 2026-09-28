import type { DisplayInfo, TargetBounds } from "../api/types";

/**
 * The client half of the coordinate contract.
 *
 * Backend targets arrive in LOGICAL GLOBAL coordinates: points, origin at the
 * virtual-screen top-left. The overlay window is positioned at the display's logical
 * origin and sized in logical units, so one CSS pixel is one point and the only
 * conversion needed is subtracting that origin.
 *
 * There is deliberately no scale-factor arithmetic here. Dividing by
 * `devicePixelRatio` in the renderer is what produced half-position highlights on
 * Retina displays; scaling now happens exactly once, in the backend, and only for
 * bounds that came from a screenshot. See `backend/app/domain/coordinates.py`.
 */

export type CssRect = {
  x: number;
  y: number;
  width: number;
  height: number;
};

/** LOGICAL GLOBAL → overlay CSS pixels. */
export function targetToCssRect(
  target: TargetBounds,
  display: DisplayInfo,
): CssRect {
  return {
    x: target.x - display.logical_x,
    y: target.y - display.logical_y,
    width: target.width,
    height: target.height,
  };
}

/** True when a rect can actually be drawn on the overlay. */
export function isDrawableRect(rect: CssRect, viewport: { width: number; height: number }): boolean {
  if (rect.width <= 0 || rect.height <= 0) return false;
  // A highlight that covers the viewport teaches nothing, and one entirely outside it
  // would silently point at nothing.
  if (rect.width >= viewport.width * 0.98 && rect.height >= viewport.height * 0.98) {
    return false;
  }
  return (
    rect.x + rect.width > 0 &&
    rect.y + rect.height > 0 &&
    rect.x < viewport.width &&
    rect.y < viewport.height
  );
}
