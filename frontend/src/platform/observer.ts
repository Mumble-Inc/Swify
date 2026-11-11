import {
  axFocus,
  axSnapshot,
  browserDisplayInfo,
  captureDisplay,
  isDesktop,
  syncOverlay,
  type AxFocus,
  type AxSnapshot,
  type CapturedFrame,
  type CaptureResult,
} from "./tauri";
import type { DisplayInfo } from "../api/types";
import { captureFailureMessage } from "../lib/messages";

/**
 * Reports what is on screen. Decides *when* to look; never what it means.
 *
 * Two kinds of reading, because they cost very different amounts:
 *
 * * **focus** — the focused element, sub-millisecond. Sampled while waiting for the
 *   user, and only sent when the signature changes, so an idle lesson sends nothing.
 * * **snapshot** — the whole window tree, ~100 ms. Taken when a step needs grounding.
 *   A captured frame is attached only when Accessibility cannot describe the window,
 *   or when the backend explicitly asked for one.
 */

const FOCUS_INTERVAL_MS = 300;

export type ObservationPayload = {
  observation_id: string;
  for_step_id: string | null;
  ax?: AxSnapshot;
  focus?: AxFocus;
  frame?: CapturedFrame;
  display: DisplayInfo;
};

export class CaptureError extends Error {
  constructor(
    readonly status: CaptureResult["status"],
    message: string,
  ) {
    super(message);
    this.name = "CaptureError";
  }
}

let counter = 0;

function nextId(): string {
  counter += 1;
  return `obs-${Date.now().toString(36)}-${counter}`;
}

async function currentDisplay(): Promise<DisplayInfo> {
  if (!isDesktop()) return browserDisplayInfo();
  return (await syncOverlay()) ?? browserDisplayInfo();
}

function axUsable(ax: AxSnapshot): boolean {
  return ax.availability === "ok" && ax.elements.length > 0;
}

export async function takeSnapshot(
  forStepId: string | null,
  opts?: { needFrame?: boolean; sessionId?: string | null },
): Promise<ObservationPayload> {
  const sessionId = opts?.sessionId ?? null;
  const [ax, focus, display] = await Promise.all([
    axSnapshot(sessionId),
    axFocus(sessionId),
    currentDisplay(),
  ]);

  if (ax.availability === "permission_denied") {
    throw new CaptureError(
      "failed",
      "I need Accessibility access to see your app. Turn on Swify in System Settings → Privacy & Security → Accessibility, then try again.",
    );
  }

  const needFrame = Boolean(opts?.needFrame) || !axUsable(ax);
  let frame: CapturedFrame | undefined;
  if (needFrame && isDesktop()) {
    const captured = await captureDisplay(false);
    if (captured.status === "ok" && captured.frame) {
      frame = captured.frame;
    } else if (!axUsable(ax)) {
      throw new CaptureError(captured.status, captureFailureMessage(captured.status));
    }
  }

  return {
    observation_id: nextId(),
    for_step_id: forStepId,
    ax,
    focus,
    frame,
    display,
  };
}

export async function takeFocusReading(
  forStepId: string | null,
  sessionId?: string | null,
): Promise<ObservationPayload> {
  const [focus, display] = await Promise.all([
    axFocus(sessionId),
    currentDisplay(),
  ]);
  return {
    observation_id: nextId(),
    for_step_id: forStepId,
    focus,
    display,
  };
}

/** Identity of a focus reading; used to skip sending unchanged readings. */
export function focusSignature(focus: AxFocus): string {
  return [
    focus.availability,
    focus.app_name,
    focus.role,
    focus.label,
    focus.window_title,
    focus.value.length > 0 ? "has-value" : "empty",
    Math.round(focus.x),
    Math.round(focus.y),
  ].join("|");
}

export type FocusWatcher = {
  stop: () => void;
};

/**
 * Samples focus and calls `onChange` when the signature differs from last time.
 *
 * `currentStep` is read on each tick rather than captured, so the watcher always tags
 * readings with the step actually on screen.
 */
export function watchFocus(
  currentStep: () => string | null,
  onChange: (payload: ObservationPayload) => void,
  sessionId: () => string | null = () => null,
): FocusWatcher {
  let stopped = false;
  let lastSignature = "";
  let timer: ReturnType<typeof setTimeout> | undefined;

  const tick = async () => {
    if (stopped) return;
    try {
      const focus = await axFocus(sessionId());
      const signature = `${currentStep() ?? ""}|${focusSignature(focus)}`;
      if (signature !== lastSignature) {
        lastSignature = signature;
        const display = await currentDisplay();
        onChange({
          observation_id: nextId(),
          for_step_id: currentStep(),
          focus,
          display,
        });
      }
    } catch (error) {
      console.warn("focus reading failed", error);
    }
    if (!stopped) {
      timer = setTimeout(tick, FOCUS_INTERVAL_MS);
    }
  };

  void tick();

  return {
    stop: () => {
      stopped = true;
      if (timer) clearTimeout(timer);
    },
  };
}
