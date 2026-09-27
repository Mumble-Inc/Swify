import {
  API_BASE,
  ScreenCaptureMeta,
  Session,
  TaskState,
  VerificationResult,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function fetchJson<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let detail: unknown = undefined;
    try {
      const body = await response.json();
      detail = body.detail ?? body;
    } catch {
      detail = await response.text();
    }
    const message =
      typeof detail === "string"
        ? detail
        : `Request failed (${response.status})`;
    throw new ApiError(message, response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export function checkBackendHealth(): Promise<{ status: string; service: string }> {
  return fetchJson<{ status: string; service: string }>("/health");
}

export function createSession(
  metadata: Record<string, unknown> = {},
): Promise<Session> {
  return fetchJson<Session>("/api/v1/sessions", {
    method: "POST",
    body: JSON.stringify({ metadata }),
  });
}

export function createTask(
  sessionId: string,
  goal: string,
): Promise<TaskState> {
  return fetchJson<TaskState>("/api/v1/tasks", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, goal }),
  });
}

export function startTask(taskId: string): Promise<TaskState> {
  return fetchJson<TaskState>(`/api/v1/tasks/${taskId}/start`, {
    method: "POST",
  });
}

export function observeScreen(
  taskId: string,
  screen: ScreenCaptureMeta,
  options?: { refreshGuide?: boolean },
): Promise<TaskState> {
  return fetchJson<TaskState>(`/api/v1/tasks/${taskId}/screen`, {
    method: "POST",
    body: JSON.stringify({
      screen,
      refresh_guide: options?.refreshGuide ?? false,
    }),
  });
}

export function verifyStep(
  taskId: string,
  stepId: string,
  context: Record<string, unknown> = {},
): Promise<VerificationResult> {
  return fetchJson<VerificationResult>(`/api/v1/tasks/${taskId}/verify`, {
    method: "POST",
    body: JSON.stringify({
      verification: { step_id: stepId, context },
    }),
  });
}

export function advanceTask(taskId: string): Promise<TaskState> {
  return fetchJson<TaskState>(`/api/v1/tasks/${taskId}/advance`, {
    method: "POST",
  });
}
