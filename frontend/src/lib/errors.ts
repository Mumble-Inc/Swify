import { ApiError } from "../api/rest";

/** Turn unknown failures (incl. Tauri invoke strings) into a user-visible message. */
export function formatError(err: unknown): string {
  if (err instanceof ApiError) {
    const detail =
      err.detail && typeof err.detail === "object"
        ? JSON.stringify(err.detail)
        : err.detail;
    return detail
      ? `API error (${err.status}): ${err.message} — ${detail}`
      : `API error (${err.status}): ${err.message}`;
  }
  if (err instanceof Error) {
    return err.message;
  }
  if (typeof err === "string") {
    return err;
  }
  if (err && typeof err === "object") {
    const record = err as Record<string, unknown>;
    if (typeof record.message === "string") {
      return record.message;
    }
  }
  try {
    return JSON.stringify(err);
  } catch {
    return String(err);
  }
}

export async function runStep<T>(step: string, fn: () => Promise<T>): Promise<T> {
  try {
    return await fn();
  } catch (err) {
    throw new Error(`${step}: ${formatError(err)}`);
  }
}
