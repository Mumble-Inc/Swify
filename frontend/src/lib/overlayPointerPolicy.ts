import { invoke, isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";

export type InteractiveRegion = () => DOMRectReadOnly | null;

export type OverlayPointerPolicyState = {
  /** Command bar input open — entire window accepts keys/clicks until dismissed. */
  inputSession: boolean;
  /** Error, complete, or debug — cursor hit-test only over registered islands. */
  selectiveIslands: boolean;
};

const HIT_PAD_PX = 6;
const POLL_MS = 32;

let regions: InteractiveRegion[] = [];
let timerId = 0;
let lastIgnore: boolean | null = null;
let inputSessionActive = false;

export function registerOverlayInteractiveRegion(getter: InteractiveRegion): () => void {
  regions.push(getter);
  return () => {
    regions = regions.filter((g) => g !== getter);
  };
}

export function isOverlayInputSessionActive(): boolean {
  return inputSessionActive;
}

/**
 * Synchronous lock for ⌘⇧Space — must run before React state updates so polling
 * cannot re-enable click-through on the next tick.
 */
export function beginOverlayInputSession(): void {
  inputSessionActive = true;
  void applyIgnoreCursorEvents(false);
}

export function endOverlayInputSession(): void {
  inputSessionActive = false;
}

function pointInRegion(x: number, y: number, rect: DOMRectReadOnly): boolean {
  return (
    x >= rect.left - HIT_PAD_PX &&
    x <= rect.right + HIT_PAD_PX &&
    y >= rect.top - HIT_PAD_PX &&
    y <= rect.bottom + HIT_PAD_PX
  );
}

function cursorHitsInteractiveRegion(x: number, y: number): boolean {
  for (const getter of regions) {
    const rect = getter();
    if (rect && pointInRegion(x, y, rect)) {
      return true;
    }
  }
  return false;
}

async function applyIgnoreCursorEvents(ignore: boolean): Promise<void> {
  if (!isTauri()) return;
  if (lastIgnore === ignore) return;
  const win = getCurrentWindow();
  await win.setIgnoreCursorEvents(ignore);
  lastIgnore = ignore;
  if (!ignore) {
    await win.setFocusable(true);
  }
}

async function pollPointer(state: OverlayPointerPolicyState): Promise<void> {
  if (!isTauri()) return;

  if (state.inputSession || inputSessionActive) {
    await applyIgnoreCursorEvents(false);
    return;
  }

  if (!state.selectiveIslands) {
    await applyIgnoreCursorEvents(true);
    return;
  }

  try {
    const ptr = await invoke<{ x: number; y: number }>("overlay_pointer_logical");
    const hit = cursorHitsInteractiveRegion(ptr.x, ptr.y);
    await applyIgnoreCursorEvents(!hit);
  } catch (err) {
    console.warn("overlay pointer poll failed", err);
    await applyIgnoreCursorEvents(false);
  }
}

export function startOverlayPointerPolicy(
  getState: () => OverlayPointerPolicyState,
): () => void {
  if (!isTauri()) {
    return () => undefined;
  }

  const tick = () => {
    void pollPointer(getState());
    timerId = window.setTimeout(tick, POLL_MS);
  };

  tick();

  return () => {
    window.clearTimeout(timerId);
    lastIgnore = null;
    inputSessionActive = false;
  };
}

/** After input session ends, apply click-through unless selective islands still need polling. */
export async function syncOverlayClickThrough(
  state: OverlayPointerPolicyState,
): Promise<void> {
  await pollPointer(state);
}

export async function focusOverlayWindow(): Promise<void> {
  if (!isTauri()) return;
  const win = getCurrentWindow();
  await applyIgnoreCursorEvents(false);
  await win.setFocusable(true);
  await win.setFocus();
}
