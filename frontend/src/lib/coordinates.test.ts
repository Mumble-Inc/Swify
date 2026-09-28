import assert from "node:assert/strict";
import { test } from "node:test";

import { isDrawableRect, targetToCssRect } from "./coordinates.ts";
import type { DisplayInfo } from "../api/types.ts";

/** 14" MacBook Pro: 1470x956 logical at 2x. */
const PRIMARY: DisplayInfo = {
  logical_x: 0,
  logical_y: 0,
  logical_width: 1470,
  logical_height: 956,
  physical_width: 2940,
  physical_height: 1912,
  scale_factor: 2,
};

const SECONDARY: DisplayInfo = {
  logical_x: 1470,
  logical_y: -120,
  logical_width: 1920,
  logical_height: 1080,
  physical_width: 1920,
  physical_height: 1080,
  scale_factor: 1,
};

test("primary display needs no offset", () => {
  const target = { x: 460, y: 55, width: 541, height: 31 };
  assert.deepEqual(targetToCssRect(target, PRIMARY), target);
});

test("retina scale factor is never applied in the renderer", () => {
  // Backend targets are already logical. Halving here is the Retina bug.
  const target = { x: 460, y: 55, width: 541, height: 31 };
  const rect = targetToCssRect(target, PRIMARY);
  assert.equal(rect.x, 460, "x must not be divided by the scale factor");
  assert.equal(rect.width, 541, "width must not be divided by the scale factor");
});

test("secondary display subtracts its logical origin", () => {
  const rect = targetToCssRect({ x: 1570, y: -60, width: 200, height: 30 }, SECONDARY);
  assert.deepEqual(rect, { x: 100, y: 60, width: 200, height: 30 });
});

test("size survives a non-zero origin unchanged", () => {
  const rect = targetToCssRect({ x: 1600, y: 0, width: 333, height: 17 }, SECONDARY);
  assert.equal(rect.width, 333);
  assert.equal(rect.height, 17);
});

const VIEWPORT = { width: 1470, height: 956 };

test("a normal target is drawable", () => {
  assert.ok(isDrawableRect({ x: 460, y: 55, width: 541, height: 31 }, VIEWPORT));
});

test("a full-viewport rect is not drawable", () => {
  assert.ok(!isDrawableRect({ x: 0, y: 0, width: 1470, height: 956 }, VIEWPORT));
});

test("a full-width toolbar is still drawable", () => {
  assert.ok(isDrawableRect({ x: 0, y: 37, width: 1470, height: 52 }, VIEWPORT));
});

test("a rect entirely off-screen is not drawable", () => {
  assert.ok(!isDrawableRect({ x: 2000, y: 55, width: 541, height: 31 }, VIEWPORT));
  assert.ok(!isDrawableRect({ x: -600, y: 55, width: 541, height: 31 }, VIEWPORT));
});

test("degenerate bounds are not drawable", () => {
  assert.ok(!isDrawableRect({ x: 10, y: 10, width: 0, height: 20 }, VIEWPORT));
  assert.ok(!isDrawableRect({ x: 10, y: 10, width: 20, height: -5 }, VIEWPORT));
});

test("a partially visible rect is drawable", () => {
  assert.ok(isDrawableRect({ x: -50, y: 55, width: 541, height: 31 }, VIEWPORT));
});
