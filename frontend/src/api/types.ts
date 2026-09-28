/** REST base URL — must match a running Swify backend. Contract: backend/README.md */
export const API_BASE =
  import.meta.env.VITE_SWIFY_API_URL ?? "http://127.0.0.1:8000";

export const wsBaseUrl = (): string => {
  const url = new URL(API_BASE);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.origin;
};

export type TargetBounds = {
  x: number;
  y: number;
  width: number;
  height: number;
};

/** Matches backend ``ScreenCaptureMeta`` (POST .../screen). */
export type ScreenCaptureMeta = {
  frame_ref: string;
  display_width?: number | null;
  display_height?: number | null;
  scale_factor?: number;
  coordinate_space?: string;
  capture_origin_x?: number | null;
  capture_origin_y?: number | null;
};

export type GuidancePayload = {
  type?: string;
  task_id?: string;
  step_id: string;
  instruction: string;
  target: TargetBounds | null;
  action?: string;
  wait_for?: string;
  frame_ref?: string | null;
};

export type TaskStep = {
  id: string;
  index: number;
  title: string;
  description: string;
  status: string;
  guidance?: GuidancePayload | null;
};

export type TaskState = {
  task_id: string;
  session_id: string;
  goal: string;
  status: string;
  scenario_id?: string | null;
  current_step_id: string | null;
  steps: TaskStep[];
  tutor_response?: string | null;
  updated_at: string;
};

export type Session = {
  id: string;
  created_at: string;
  metadata: Record<string, unknown>;
};

export type VerificationResult = {
  step_id: string;
  status: "passed" | "failed" | "inconclusive";
  message: string;
  details?: Record<string, unknown>;
};

export type WsServerEnvelope = {
  type: string;
  session_id?: string | null;
  task_id?: string | null;
  payload: Record<string, unknown>;
  timestamp?: string;
};

export type WsClientMessage = {
  type: string;
  task_id?: string;
  payload?: Record<string, unknown>;
};

export const WS_SERVER_TYPES = [
  "session_started",
  "task_started",
  "guide",
  "waiting_for_user",
  "verification_started",
  "verification_result",
  "step_completed",
  "next_step",
  "task_completed",
  "error",
  "screen_ready",
  "overlay_ready",
] as const;

export type WsServerMessageType = (typeof WS_SERVER_TYPES)[number];
