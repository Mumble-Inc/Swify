import { emit, listen } from "@tauri-apps/api/event";

import { isDesktop } from "../platform/tauri";

/**
 * Messages between the command window and the overlay window.
 *
 * The overlay window is the only backend client: it owns the session, the socket, and
 * the observation loop. The command window is presentation only and forwards the goal
 * here, which keeps one source of truth on the client as well as on the server.
 *
 * In a browser (development) the two views run in one page, so the same API is backed
 * by a DOM event target.
 */

export type GoalSubmitted = { goal: string };

export type CommandStatus = {
  state: "idle" | "working" | "guiding" | "completed" | "error";
  /** User-facing copy. Already safe to display. */
  message: string;
  stepNumber?: number;
  stepTotal?: number;
  canStop?: boolean;
};

const GOAL_EVENT = "swify://goal-submitted";
const STATUS_EVENT = "swify://command-status";
const DISMISS_EVENT = "swify://dismiss";
const CANCEL_EVENT = "swify://cancel";

const localBus = new EventTarget();

async function publish<T>(name: string, payload: T): Promise<void> {
  if (isDesktop()) {
    await emit(name, payload);
    return;
  }
  localBus.dispatchEvent(new CustomEvent(name, { detail: payload }));
}

function subscribe<T>(name: string, handler: (payload: T) => void): () => void {
  if (isDesktop()) {
    let unlisten: (() => void) | undefined;
    void listen<T>(name, (event) => handler(event.payload)).then((fn) => {
      unlisten = fn;
    });
    return () => unlisten?.();
  }
  const wrapped = (event: Event) => handler((event as CustomEvent<T>).detail);
  localBus.addEventListener(name, wrapped);
  return () => localBus.removeEventListener(name, wrapped);
}

export const submitGoal = (goal: string) => publish<GoalSubmitted>(GOAL_EVENT, { goal });
export const onGoalSubmitted = (handler: (payload: GoalSubmitted) => void) =>
  subscribe<GoalSubmitted>(GOAL_EVENT, handler);

export const publishStatus = (status: CommandStatus) =>
  publish<CommandStatus>(STATUS_EVENT, status);
export const onStatus = (handler: (status: CommandStatus) => void) =>
  subscribe<CommandStatus>(STATUS_EVENT, handler);

export const requestDismiss = () => publish(DISMISS_EVENT, {});
export const onDismiss = (handler: () => void) => subscribe(DISMISS_EVENT, handler);

export const requestCancel = () => publish(CANCEL_EVENT, {});
export const onCancel = (handler: () => void) => subscribe(CANCEL_EVENT, handler);
