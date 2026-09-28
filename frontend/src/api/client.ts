import { invoke } from "@tauri-apps/api/core";

import type { TaskState } from "./types";
import type { ObservationPayload } from "../platform/observer";
import { isDesktop } from "../platform/tauri";

/** REST calls. Only two exist: create a session, start a lesson. */

let cachedBase: string | null = null;
let resolving: Promise<string> | null = null;

async function baseUrl(): Promise<string> {
  if (cachedBase) return cachedBase;
  if (!resolving) {
    resolving = (async () => {
      if (isDesktop()) {
        try {
          const url = await invoke<string>("backend_url");
          if (url?.trim()) {
            cachedBase = url.trim().replace(/\/$/, "");
            return cachedBase;
          }
        } catch {
          // Fall through to the env default.
        }
      }
      const configured = import.meta.env.VITE_SWIFY_API_URL as string | undefined;
      cachedBase = (configured?.trim() || "http://127.0.0.1:8000").replace(/\/$/, "");
      return cachedBase;
    })();
  }
  return resolving;
}

export async function wsUrl(sessionId: string): Promise<string> {
  const http = await baseUrl();
  const scheme = http.startsWith("https") ? "wss" : "ws";
  return `${http.replace(/^https?/, scheme)}/ws/${sessionId}`;
}

/** A backend failure the caller can present. `detail` is never shown raw. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(detail || `request failed (${status})`);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${await baseUrl()}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "offline");
  }

  if (!response.ok) {
    let detail = "";
    try {
      const body = await response.json();
      detail = typeof body?.detail === "string" ? body.detail : "";
    } catch {
      detail = "";
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export type Health = {
  status: string;
  service: string;
  version: string;
  model_provider: boolean;
};

export async function waitForHealth(tries = 40): Promise<Health> {
  let last: unknown;
  for (let i = 0; i < tries; i += 1) {
    try {
      return await request<Health>("/health");
    } catch (error) {
      last = error;
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
  }
  throw last instanceof Error ? last : new ApiError(0, "offline");
}

export function checkHealth(): Promise<Health> {
  return request<Health>("/health");
}

export async function createSession(): Promise<string> {
  const body = await request<{ id: string }>("/api/v1/sessions", {
    method: "POST",
  });
  return body.id;
}

export function startLesson(
  sessionId: string,
  goal: string,
  observation: ObservationPayload,
): Promise<TaskState> {
  return request<TaskState>("/api/v1/lessons", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, goal, observation }),
  });
}
