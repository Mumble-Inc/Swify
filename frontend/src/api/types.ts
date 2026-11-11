/** Wire types. Mirrors `backend/app/schemas` and the WebSocket contract. */

export type TargetBounds = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export type DisplayInfo = {
  logical_x: number;
  logical_y: number;
  logical_width: number;
  logical_height: number;
  physical_width: number;
  physical_height: number;
  scale_factor: number;
};

export type TaskPhase =
  | "created"
  | "capturing"
  | "analyzing"
  | "guiding"
  | "waiting_for_user"
  | "verifying"
  | "advancing"
  | "completed"
  | "failed";

export type StepSummary = {
  id: string;
  index: number;
  title: string;
  instruction: string;
  status: "pending" | "active" | "waiting_for_user" | "completed" | "skipped";
  target_found: boolean;
};

export type TaskState = {
  task_id: string;
  session_id: string;
  goal: string;
  phase: TaskPhase;
  summary: string;
  intent: string;
  current_step_id: string | null;
  failure: string;
  steps: StepSummary[];
  /** Present when the server has already grounded step one (REST fallback for WS). */
  current_guide?: Guide | null;
};

/** A `guide` event: what to highlight and what to say. */
export type Guide = {
  task_id: string;
  step_id: string;
  step_number: number;
  step_total: number;
  instruction: string;
  action: "click" | "type" | "scroll" | "observe";
  target_found: boolean;
  /** LOGICAL GLOBAL coordinates. See `lib/coordinates.ts`. */
  target: TargetBounds | null;
  target_label: string;
  target_confidence: number;
  coordinate_space: "logical_global";
  observation_id: string;
  display: DisplayInfo;
  /** True when the user can fix the situation and retry. */
  recoverable: boolean;
};

export type VerificationEvent = {
  step_id: string;
  observation_id: string;
  outcome: "passed" | "pending" | "mismatch" | "uncertain" | "failed";
  evidence: string[];
};

export type ObservationRequest = {
  need_snapshot?: boolean;
  need_frame?: boolean;
  step_id?: string;
};

export type ServerEvent =
  | { type: "session_started"; payload: Record<string, never> }
  | { type: "task_state"; task_id: string; payload: TaskState }
  | { type: "guide"; task_id: string; payload: Guide }
  | { type: "verification"; task_id: string; payload: VerificationEvent }
  | { type: "step_completed"; task_id: string; payload: { step_id: string; evidence: string[] } }
  | { type: "task_completed"; task_id: string; payload: TaskState }
  | { type: "task_failed"; task_id: string; payload: TaskState & { message: string } }
  | { type: "observation_request"; task_id: string; payload: ObservationRequest }
  | { type: "error"; payload: { message: string } };

export type ServerEventType = ServerEvent["type"];
