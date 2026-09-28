import type { CssRect } from "./coordinates";

/**
 * Where the instruction card goes.
 *
 * Preference order is below → above → right → left, and a side is only used if the
 * card fits there without overlapping the target. The card must also stay clear of
 * the menu bar and the Dock, which the overlay covers but the user still needs.
 */

export type Side = "below" | "above" | "right" | "left";

export type Placement = {
  top: number;
  left: number;
  side: Side;
  /** Offset of the notch along the card's leading edge, so it points at the target. */
  notchOffset: number;
};

export type Size = { width: number; height: number };
export type Viewport = { width: number; height: number };

/** Gap between the target ring and the card. Leaves the ring's glow visible. */
const GAP = 14;
/** Minimum distance from the viewport edges. */
const MARGIN = 16;

/**
 * Screen furniture the overlay must not obscure, as a fraction of display height.
 * The menu bar is ~25pt and the Dock ~70–90pt depending on size and magnification;
 * these are proportional so they hold on any display rather than being tuned to one.
 */
const MENU_BAR = 0.035;
const DOCK = 0.1;

export function safeArea(viewport: Viewport) {
  return {
    top: Math.max(28, Math.round(viewport.height * MENU_BAR)),
    bottom: Math.max(76, Math.round(viewport.height * DOCK)),
  };
}

function overlaps(a: { top: number; left: number } & Size, b: CssRect): boolean {
  // A few points of separation so the card never touches the ring.
  const pad = 6;
  return (
    a.left < b.x + b.width + pad &&
    a.left + a.width > b.x - pad &&
    a.top < b.y + b.height + pad &&
    a.top + a.height > b.y - pad
  );
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(value, max));
}

export function placeCard(
  target: CssRect | null,
  card: Size,
  viewport: Viewport,
): Placement {
  const safe = safeArea(viewport);
  const minTop = safe.top + MARGIN;
  const maxTop = viewport.height - safe.bottom - card.height;
  const minLeft = MARGIN;
  const maxLeft = viewport.width - MARGIN - card.width;

  // No target: sit just above the Dock, centred. The card is the whole message.
  if (!target) {
    return {
      top: clamp(viewport.height - safe.bottom - card.height, minTop, Math.max(minTop, maxTop)),
      left: clamp((viewport.width - card.width) / 2, minLeft, Math.max(minLeft, maxLeft)),
      side: "above",
      notchOffset: card.width / 2,
    };
  }

  const centreX = target.x + target.width / 2;
  const centreY = target.y + target.height / 2;

  const candidates: Array<{ side: Side; top: number; left: number }> = [
    { side: "below", top: target.y + target.height + GAP, left: centreX - card.width / 2 },
    { side: "above", top: target.y - card.height - GAP, left: centreX - card.width / 2 },
    { side: "right", top: centreY - card.height / 2, left: target.x + target.width + GAP },
    { side: "left", top: centreY - card.height / 2, left: target.x - card.width - GAP },
  ];

  for (const candidate of candidates) {
    const top = clamp(candidate.top, minTop, Math.max(minTop, maxTop));
    const left = clamp(candidate.left, minLeft, Math.max(minLeft, maxLeft));
    const box = { top, left, ...card };
    // Clamping can push a card back over the target, so re-check after clamping.
    if (!overlaps(box, target)) {
      return {
        top,
        left,
        side: candidate.side,
        notchOffset: notchFor(candidate.side, box, card, target),
      };
    }
  }

  // Every side is blocked (a target filling the safe area). Fall back to the top
  // band, which is the one place guaranteed not to hide the target's lower edge.
  const top = minTop;
  const left = clamp(centreX - card.width / 2, minLeft, Math.max(minLeft, maxLeft));
  return { top, left, side: "above", notchOffset: card.width / 2 };
}

function notchFor(
  side: Side,
  box: { top: number; left: number },
  card: Size,
  target: CssRect,
): number {
  if (side === "below" || side === "above") {
    const centreX = target.x + target.width / 2;
    // Keep the notch inside the card's rounded corners.
    return clamp(centreX - box.left, 18, card.width - 18);
  }
  const centreY = target.y + target.height / 2;
  return clamp(centreY - box.top, 18, card.height - 18);
}
