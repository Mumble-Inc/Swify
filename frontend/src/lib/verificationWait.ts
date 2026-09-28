import type { VerificationResult } from "../api/types";

/**
 * Backend verify_task may run a full VLM analyze pass (often 25–90s).
 * Phase 1: wait for server acknowledgement (verification_started).
 * Phase 2: wait for verification_result after acknowledgement.
 */
export const VERIFICATION_ACK_TIMEOUT_MS = 45_000;
export const VERIFICATION_ACTIVE_TIMEOUT_MS = 120_000;

export type VerificationWaitPhase = "awaiting_ack" | "awaiting_result" | "settled";

export type VerificationWaitDiagnostics = {
  stepId: string;
  phase: VerificationWaitPhase;
  startedAtMs: number;
  ackAtMs: number | null;
  settledAtMs: number | null;
  timeoutMs: number | null;
  error: string | null;
};

export type VerificationWaitEvent =
  | { type: "verification_started"; stepId: string; atMs: number }
  | { type: "verification_result"; stepId: string; result: VerificationResult; atMs: number }
  | { type: "tick"; atMs: number };

export function initialVerificationWaitDiagnostics(stepId: string, atMs: number): VerificationWaitDiagnostics {
  return {
    stepId,
    phase: "awaiting_ack",
    startedAtMs: atMs,
    ackAtMs: null,
    settledAtMs: null,
    timeoutMs: VERIFICATION_ACK_TIMEOUT_MS,
    error: null,
  };
}

export function applyVerificationWaitEvent(
  diag: VerificationWaitDiagnostics,
  event: VerificationWaitEvent,
): VerificationWaitDiagnostics {
  if (event.type === "tick" || diag.phase === "settled") {
    return diag;
  }

  if (event.stepId !== diag.stepId) {
    return diag;
  }

  if (event.type === "verification_started") {
    return {
      ...diag,
      phase: "awaiting_result",
      ackAtMs: event.atMs,
      timeoutMs: VERIFICATION_ACTIVE_TIMEOUT_MS,
      error: null,
    };
  }

  if (event.type === "verification_result") {
    return {
      ...diag,
      phase: "settled",
      settledAtMs: event.atMs,
      timeoutMs: null,
      error: null,
    };
  }

  return diag;
}

export function verificationWaitTimedOut(diag: VerificationWaitDiagnostics, atMs: number): VerificationWaitDiagnostics {
  const phase = diag.phase;
  const message =
    phase === "awaiting_ack"
      ? "Timed out waiting for verification_started from the server."
      : "Timed out waiting for verification_result (server verification still running).";
  return {
    ...diag,
    phase: "settled",
    settledAtMs: atMs,
    error: message,
  };
}

export function deadlineForVerificationWait(diag: VerificationWaitDiagnostics): number {
  const base = diag.ackAtMs ?? diag.startedAtMs;
  const budget = diag.timeoutMs ?? VERIFICATION_ACK_TIMEOUT_MS;
  return base + budget;
}
