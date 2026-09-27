import type { ScreenCaptureMeta, TargetBounds } from "../api/types";
import type { CssRect, OverlayLayoutSnapshot } from "./overlayWindow";

export type GuideDiagnostics = {
  updatedAt: string;
  taskId: string | null;
  stepId: string | null;
  screen: ScreenCaptureMeta | null;
  backendTarget: TargetBounds | null;
  overlayCssTarget: CssRect | null;
  layout: OverlayLayoutSnapshot | null;
  understandingSource: string | null;
  backendDiagnostics: Record<string, unknown> | null;
  lastCapturePreviewBase64: string | null;
  lastError: string | null;
  stepLifecycle: string[];
};

const MAX_LIFECYCLE = 40;

let state: GuideDiagnostics = {
  updatedAt: "",
  taskId: null,
  stepId: null,
  screen: null,
  backendTarget: null,
  overlayCssTarget: null,
  layout: null,
  understandingSource: null,
  backendDiagnostics: null,
  lastCapturePreviewBase64: null,
  lastError: null,
  stepLifecycle: [],
};

const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((fn) => fn());
}

export function subscribeGuideDiagnostics(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getGuideDiagnostics(): GuideDiagnostics {
  return state;
}

export function patchGuideDiagnostics(patch: Partial<GuideDiagnostics>): void {
  state = { ...state, ...patch, updatedAt: new Date().toISOString() };
  emit();
}

export function logStepLifecycle(event: string): void {
  const line = `${new Date().toISOString()} ${event}`;
  const next = [...state.stepLifecycle, line];
  patchGuideDiagnostics({
    stepLifecycle: next.length > MAX_LIFECYCLE ? next.slice(-MAX_LIFECYCLE) : next,
  });
}
