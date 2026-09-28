import type { ScreenCaptureMeta, TargetBounds } from "../api/types";

export type { TargetBounds };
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
  placement: "above" | "below" | "left" | "right" | "top-band";
  transform?: string;
};

const INSTRUCTION_GAP = 12;
const TARGET_CLEARANCE = 10;

export type SafeViewportInsets = {
  top: number;
  bottom: number;
};

/** Usable overlay area (menu bar + Dock) as a fraction of logical monitor height. */
export function safeViewportInsets(viewportHeight: number): SafeViewportInsets {
  return {
    top: Math.max(28, Math.round(viewportHeight * 0.03)),
    bottom: Math.max(72, Math.round(viewportHeight * 0.11)),
  };
}

type CardBox = { top: number; left: number; width: number; height: number };

function cardOverlapsTarget(card: CardBox, target: CssRect): boolean {
  const pad = TARGET_CLEARANCE;
  return (
    card.left < target.x + target.width + pad &&
    card.left + card.width > target.x - pad &&
    card.top < target.y + target.height + pad &&
    card.top + card.height > target.y - pad
  );
}

function clampCardInViewport(
  top: number,
  left: number,
  cardW: number,
  cardH: number,
  viewport: { width: number; height: number },
  safe: SafeViewportInsets,
): CardBox {
  const sidePad = 16;
  const maxBottom = viewport.height - safe.bottom;
  return {
    top: Math.max(safe.top, Math.min(top, maxBottom - cardH)),
    left: Math.max(sidePad, Math.min(left, viewport.width - sidePad - cardW)),
    width: cardW,
    height: cardH,
  };
}

function placementFromCard(
  card: CardBox,
  placement: InstructionPlacement["placement"],
  sidePad: number,
  cardMaxWidth: number,
): InstructionPlacement {
  return {
    top: card.top,
    left: card.left,
    right: sidePad,
    maxWidth: cardMaxWidth,
    placement,
  };
}

/** Keep instruction card inside the overlay; never overlap the target rect. */
export function placeInstructionNearTarget(
  target: CssRect | null,
  viewport: { width: number; height: number },
  cardSize: { width: number; height: number },
  insets?: SafeViewportInsets,
): InstructionPlacement {
  const sidePad = 16;
  const safe = insets ?? safeViewportInsets(viewport.height);
  const cardMaxWidth = Math.min(360, viewport.width - sidePad * 2);
  const cardW = Math.min(Math.max(cardSize.width, 100), cardMaxWidth);
  const cardH = Math.max(cardSize.height, 28);

  if (!target) {
    const cardH = Math.max(cardSize.height, 28);
    const bottom = Math.max(safe.bottom + 12, viewport.height - safe.bottom - cardH);
    return {
      top: Math.max(safe.top, bottom),
      left: sidePad,
      right: sidePad,
      maxWidth: Math.min(420, viewport.width - sidePad * 2),
      placement: "top-band",
    };
  }

  const targetCenterX = target.x + target.width / 2;
  const targetCenterY = target.y + target.height / 2;
  const gap =
    target.y < safe.top + 72 ? INSTRUCTION_GAP + 14 : INSTRUCTION_GAP;

  const candidates: Array<{ placement: InstructionPlacement["placement"]; card: CardBox }> = [];

  const belowTop = target.y + target.height + gap;
  const belowLeft = targetCenterX - cardW / 2;
  candidates.push({
    placement: "below",
    card: clampCardInViewport(belowTop, belowLeft, cardW, cardH, viewport, safe),
  });

  const aboveTop = target.y - cardH - gap;
  const aboveLeft = targetCenterX - cardW / 2;
  candidates.push({
    placement: "above",
    card: clampCardInViewport(aboveTop, aboveLeft, cardW, cardH, viewport, safe),
  });

  const rightLeft = target.x + target.width + gap;
  const rightTop = targetCenterY - cardH / 2;
  candidates.push({
    placement: "right",
    card: clampCardInViewport(rightTop, rightLeft, cardW, cardH, viewport, safe),
  });

  const leftLeft = target.x - cardW - gap;
  const leftTop = targetCenterY - cardH / 2;
  candidates.push({
    placement: "left",
    card: clampCardInViewport(leftTop, leftLeft, cardW, cardH, viewport, safe),
  });

  for (const { placement, card } of candidates) {
    if (!cardOverlapsTarget(card, target)) {
      return placementFromCard(card, placement, sidePad, cardMaxWidth);
    }
  }

  const farBelow = clampCardInViewport(
    target.y + target.height + INSTRUCTION_GAP * 2,
    sidePad,
    cardW,
    cardH,
    viewport,
    safe,
  );
  if (!cardOverlapsTarget(farBelow, target)) {
    return placementFromCard(farBelow, "below", sidePad, cardMaxWidth);
  }

  return {
    top: safe.top,
    left: sidePad,
    right: sidePad,
    maxWidth: viewport.width - sidePad * 2,
    placement: "top-band",
  };
}

export function isFullScreenTarget(
  target: TargetBounds | null,
  screen: ScreenCaptureMeta | null,
): boolean {
  if (!target || !screen?.display_width || !screen?.display_height) {
    return false;
  }
  const w = screen.display_width;
  const h = screen.display_height;
  return target.width >= w * 0.9 && target.height >= h * 0.9;
}
