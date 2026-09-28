import { createTask, observeScreen, startTask } from "../api/rest";
import { GuidancePayload, TaskState } from "../api/types";
import { SwifyWsClient } from "../api/ws";
import { runStep } from "./errors";
import { captureTaskFrame } from "./taskFrame";
import { patchGuideDiagnostics } from "./guideDiagnostics";

export function guideFromTaskState(state: TaskState): GuidancePayload | null {
  const stepId = state.current_step_id;
  if (!stepId) return null;
  const step = state.steps.find((s) => s.id === stepId);
  return step?.guidance ?? null;
}

/**
 * Start a tutoring task with the given goal text.
 * Voice input should call this same function with transcribed text later.
 */
export async function submitGoal(
  sessionId: string,
  goal: string,
): Promise<{
  taskId: string;
  created: TaskState;
  started: TaskState;
  initialGuide: GuidancePayload | null;
  screen: import("../api/types").ScreenCaptureMeta | null;
}> {
  const trimmed = goal.trim();
  if (!trimmed) {
    throw new Error("Please describe what you want to do.");
  }

  const created = await runStep("create task", () =>
    createTask(sessionId, trimmed),
  );

  const frame = await runStep("capture screen", () => captureTaskFrame());
  if (frame) {
    await runStep("upload screen metadata", () =>
      observeScreen(created.task_id, frame.screen),
    );
  }

  const started = await runStep("start task", () => startTask(created.task_id));
  return {
    taskId: created.task_id,
    created,
    started,
    initialGuide: guideFromTaskState(started),
    screen: frame?.screen ?? null,
  };
}

export type SubmitGoalResult = Awaited<ReturnType<typeof submitGoal>>;

/** Wire once per WebSocket; safe to call again only after a new session. */
export function attachTaskWsHandlers(
  ws: SwifyWsClient,
  handlers: {
    onGuide: (guide: GuidancePayload) => void;
    onTaskCompleted: () => void;
    onError: (message: string) => void;
  },
): void {
  ws.on("guide", (envelope) => {
    const pipeline = envelope.payload.pipeline;
    if (pipeline && typeof pipeline === "object") {
      const p = pipeline as Record<string, unknown>;
      patchGuideDiagnostics({
        understandingSource: typeof p.source === "string" ? p.source : null,
        backendDiagnostics: p,
        detectedElements: Array.isArray(p.detected_elements)
          ? (p.detected_elements as Array<Record<string, unknown>>)
          : [],
        groundingCandidates: Array.isArray(p.grounding_candidates)
          ? (p.grounding_candidates as Array<Record<string, unknown>>)
          : [],
      });
    }
    const taskId =
      typeof envelope.task_id === "string" ? envelope.task_id : undefined;
    const guide = guideFromPayload(envelope.payload, taskId);
    if (guide) handlers.onGuide(guide);
  });

  ws.on("task_completed", () => {
    handlers.onTaskCompleted();
  });

  ws.on("error", (envelope) => {
    handlers.onError(String(envelope.payload.message ?? "WebSocket error"));
  });
}

function guideFromPayload(
  payload: Record<string, unknown>,
  taskId?: string,
): GuidancePayload | null {
  const stepId = payload.step_id;
  const instruction = payload.instruction;
  if (typeof stepId !== "string" || typeof instruction !== "string") {
    return null;
  }

  let target: GuidancePayload["target"] = null;
  const rawTarget = payload.target;
  if (rawTarget && typeof rawTarget === "object") {
    const t = rawTarget as Record<string, unknown>;
    if (
      typeof t.x === "number" &&
      typeof t.y === "number" &&
      typeof t.width === "number" &&
      typeof t.height === "number"
    ) {
      target = { x: t.x, y: t.y, width: t.width, height: t.height };
    }
  }

  let frameRef: string | null = null;
  const pipeline = payload.pipeline;
  if (pipeline && typeof pipeline === "object") {
    const fr = (pipeline as Record<string, unknown>).frame_ref;
    if (typeof fr === "string" && fr.trim()) {
      frameRef = fr.trim();
    }
  }

  return {
    type: typeof payload.type === "string" ? payload.type : "guide",
    task_id: taskId,
    step_id: stepId,
    instruction,
    target,
    action: typeof payload.action === "string" ? payload.action : undefined,
    wait_for: typeof payload.wait_for === "string" ? payload.wait_for : undefined,
    frame_ref: frameRef,
  };
}
