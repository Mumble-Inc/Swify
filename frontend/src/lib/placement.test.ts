import assert from "node:assert/strict";
import { test } from "node:test";

import { placeCard, safeArea } from "./placement.ts";

const VIEWPORT = { width: 1470, height: 956 };
const CARD = { width: 300, height: 56 };

function overlapsTarget(
  placement: { top: number; left: number },
  card: { width: number; height: number },
  target: { x: number; y: number; width: number; height: number },
): boolean {
  return (
    placement.left < target.x + target.width &&
    placement.left + card.width > target.x &&
    placement.top < target.y + target.height &&
    placement.top + card.height > target.y
  );
}

test("prefers below the target", () => {
  const target = { x: 600, y: 300, width: 200, height: 40 };
  const p = placeCard(target, CARD, VIEWPORT);
  assert.equal(p.side, "below");
  assert.ok(p.top > target.y + target.height);
});

test("never covers the target", () => {
  const targets = [
    { x: 460, y: 55, width: 541, height: 31 },
    { x: 0, y: 0, width: 200, height: 40 },
    { x: 1200, y: 900, width: 250, height: 44 },
    { x: 600, y: 480, width: 300, height: 300 },
    { x: 20, y: 400, width: 60, height: 60 },
    { x: 0, y: 37, width: 1470, height: 52 },
  ];
  for (const target of targets) {
    const p = placeCard(target, CARD, VIEWPORT);
    assert.ok(
      !overlapsTarget(p, CARD, target),
      `card overlapped target ${JSON.stringify(target)} with ${JSON.stringify(p)}`,
    );
  }
});

test("stays clear of the menu bar", () => {
  const safe = safeArea(VIEWPORT);
  // A target right under the menu bar must push the card downwards.
  const p = placeCard({ x: 460, y: 55, width: 541, height: 31 }, CARD, VIEWPORT);
  assert.ok(p.top >= safe.top, `top ${p.top} must clear menu bar ${safe.top}`);
});

test("stays clear of the Dock", () => {
  const safe = safeArea(VIEWPORT);
  const p = placeCard({ x: 600, y: 930, width: 200, height: 20 }, CARD, VIEWPORT);
  assert.ok(
    p.top + CARD.height <= VIEWPORT.height - safe.bottom + 1,
    `bottom ${p.top + CARD.height} must clear Dock`,
  );
});

test("stays inside the viewport horizontally", () => {
  for (const x of [-100, 0, 700, 1400, 1600]) {
    const p = placeCard({ x, y: 400, width: 120, height: 30 }, CARD, VIEWPORT);
    assert.ok(p.left >= 0, `left ${p.left}`);
    assert.ok(p.left + CARD.width <= VIEWPORT.width, `right ${p.left + CARD.width}`);
  }
});

test("uses a side when vertical space is unavailable", () => {
  // A tall target leaves no room above or below inside the safe area.
  const p = placeCard({ x: 500, y: 60, width: 200, height: 820 }, CARD, VIEWPORT);
  assert.ok(p.side === "right" || p.side === "left", `chose ${p.side}`);
});

test("goes left when there is no room on the right", () => {
  const p = placeCard({ x: 1100, y: 60, width: 340, height: 820 }, CARD, VIEWPORT);
  assert.equal(p.side, "left");
});

test("centres above the Dock when there is no target", () => {
  const p = placeCard(null, CARD, VIEWPORT);
  assert.equal(p.left, (VIEWPORT.width - CARD.width) / 2);
  assert.ok(p.top > VIEWPORT.height / 2);
});

test("notch points at the target and stays inside the corners", () => {
  const target = { x: 600, y: 300, width: 200, height: 40 };
  const p = placeCard(target, CARD, VIEWPORT);
  assert.ok(p.notchOffset >= 18 && p.notchOffset <= CARD.width - 18);
  // Centre of the target is 700; the card's left edge plus the notch should match.
  assert.ok(Math.abs(p.left + p.notchOffset - 700) < 1);
});

test("notch clamps for a target near the screen edge", () => {
  const target = { x: 0, y: 300, width: 40, height: 40 };
  const p = placeCard(target, CARD, VIEWPORT);
  assert.ok(p.notchOffset >= 18, `notch ${p.notchOffset} must stay inside the corner`);
});

test("handles a small viewport without producing negative positions", () => {
  const small = { width: 480, height: 320 };
  const p = placeCard({ x: 200, y: 150, width: 80, height: 30 }, CARD, small);
  assert.ok(p.top >= 0 && p.left >= 0, JSON.stringify(p));
});
