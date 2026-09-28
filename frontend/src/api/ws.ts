import {
  VerificationResult,
  wsBaseUrl,
  WsClientMessage,
  WsServerEnvelope,
} from "./types";
import {
  VERIFICATION_ACK_TIMEOUT_MS,
  VERIFICATION_ACTIVE_TIMEOUT_MS,
  VerificationWaitDiagnostics,
  applyVerificationWaitEvent,
  deadlineForVerificationWait,
  initialVerificationWaitDiagnostics,
  verificationWaitTimedOut,
} from "../lib/verificationWait";
import { verificationWaiterKey } from "../lib/stepLifecycle";

export type WsHandler = (envelope: WsServerEnvelope) => void;

type VerificationWaitHandle = {
  waiterKey: string;
  taskId: string;
  stepId: string;
  resolve: (result: VerificationResult) => void;
  reject: (err: Error) => void;
  timer: ReturnType<typeof setTimeout>;
  diagnostics: VerificationWaitDiagnostics;
  onDiagnostics?: (diag: VerificationWaitDiagnostics) => void;
};

export class SwifyWsClient {
  private ws: WebSocket | null = null;
  private handlers = new Map<string, Set<WsHandler>>();
  private verificationWaiters = new Map<string, VerificationWaitHandle>();
  private pendingVerificationResults = new Map<string, VerificationResult>();

  connect(sessionId: string): Promise<void> {
    return new Promise((resolve, reject) => {
      const url = `${wsBaseUrl()}/ws/${sessionId}`;
      const socket = new WebSocket(url);
      this.ws = socket;

      socket.addEventListener("open", () => resolve());

      socket.addEventListener("message", (event) => {
        let envelope: WsServerEnvelope;
        try {
          envelope = JSON.parse(String(event.data)) as WsServerEnvelope;
        } catch {
          this.emit("error", {
            type: "error",
            payload: { message: "Invalid JSON from server" },
          });
          return;
        }

        if (envelope.type === "verification_started") {
          this.noteVerificationStarted(envelope);
        }

        if (envelope.type === "verification_result") {
          this.resolveVerificationWaiter(envelope);
        }

        this.emit(envelope.type, envelope);
        this.emit("*", envelope);
      });

      socket.addEventListener("close", (event) => {
        if (event.code === 4404) {
          this.emit("error", {
            type: "error",
            payload: {
              message:
                "WebSocket closed (4404): session not found. Create the session via REST before connecting.",
            },
          });
        }
        this.rejectAllVerificationWaiters(
          new Error(`WebSocket closed (code ${event.code})`),
        );
      });

      socket.addEventListener("error", () => {
        reject(new Error("WebSocket connection failed"));
      });
    });
  }

  on(type: string, handler: WsHandler): () => void {
    if (!this.handlers.has(type)) {
      this.handlers.set(type, new Set());
    }
    this.handlers.get(type)!.add(handler);
    return () => this.handlers.get(type)?.delete(handler);
  }

  send(message: WsClientMessage): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      throw new Error("WebSocket is not connected");
    }
    this.ws.send(JSON.stringify(message));
  }

  sendUserAction(
    taskId: string,
    stepId: string,
    actionType = "click",
  ): void {
    this.send({
      type: "user_action",
      task_id: taskId,
      payload: { step_id: stepId, action_type: actionType },
    });
  }

  sendVerificationRequest(
    taskId: string,
    stepId: string,
    context?: Record<string, unknown>,
  ): void {
    this.send({
      type: "verification_request",
      task_id: taskId,
      payload: { step_id: stepId, context: context ?? {} },
    });
  }

  /**
   * Register before sendVerificationRequest to avoid missing fast results.
   * Two-phase timeout: ack (verification_started) then active (verification_result).
   */
  waitForVerificationResult(
    taskId: string,
    stepId: string,
    options?: {
      onDiagnostics?: (diag: VerificationWaitDiagnostics) => void;
    },
  ): Promise<VerificationResult> {
    const waiterKey = verificationWaiterKey(taskId, stepId);
    const pending = this.pendingVerificationResults.get(waiterKey);
    if (pending) {
      if (pending.step_id !== stepId) {
        this.pendingVerificationResults.delete(waiterKey);
      } else {
        this.pendingVerificationResults.delete(waiterKey);
        return Promise.resolve(pending);
      }
    }

    const existing = this.verificationWaiters.get(waiterKey);
    if (existing) {
      clearTimeout(existing.timer);
      existing.reject(new Error("Verification wait superseded by a new request"));
      this.verificationWaiters.delete(waiterKey);
    }

    return new Promise((resolve, reject) => {
      const startedAtMs = performance.now();
      const diagnostics = initialVerificationWaitDiagnostics(stepId, startedAtMs);
      options?.onDiagnostics?.(diagnostics);

      const scheduleTimer = (handle: VerificationWaitHandle) => {
        clearTimeout(handle.timer);
        const deadline = deadlineForVerificationWait(handle.diagnostics);
        const delay = Math.max(0, deadline - performance.now());
        handle.timer = setTimeout(() => {
          const timed = verificationWaitTimedOut(handle.diagnostics, performance.now());
          handle.diagnostics = timed;
          handle.onDiagnostics?.(timed);
          this.verificationWaiters.delete(waiterKey);
          reject(new Error(timed.error ?? "Verification wait timed out"));
        }, delay);
      };

      const handle: VerificationWaitHandle = {
        waiterKey,
        taskId,
        stepId,
        resolve,
        reject,
        timer: setTimeout(() => undefined, 0),
        diagnostics,
        onDiagnostics: options?.onDiagnostics,
      };

      scheduleTimer(handle);
      this.verificationWaiters.set(waiterKey, handle);
    });
  }

  getLastVerificationWaitDiagnostics(
    taskId: string,
    stepId: string,
  ): VerificationWaitDiagnostics | null {
    const handle = this.verificationWaiters.get(verificationWaiterKey(taskId, stepId));
    return handle?.diagnostics ?? null;
  }

  close(): void {
    this.rejectAllVerificationWaiters(new Error("WebSocket closed by client"));
    this.ws?.close();
    this.ws = null;
    this.handlers.clear();
    this.pendingVerificationResults.clear();
  }

  private emit(type: string, envelope: WsServerEnvelope): void {
    const set = this.handlers.get(type);
    if (!set) return;
    for (const handler of set) {
      handler(envelope);
    }
  }

  private noteVerificationStarted(envelope: WsServerEnvelope): void {
    const stepId = String(envelope.payload.step_id ?? "");
    const taskId = String(envelope.task_id ?? "");
    const handle = this.verificationWaiters.get(verificationWaiterKey(taskId, stepId));
    if (!handle) return;

    handle.diagnostics = applyVerificationWaitEvent(handle.diagnostics, {
      type: "verification_started",
      stepId,
      atMs: performance.now(),
    });
    handle.onDiagnostics?.(handle.diagnostics);

    clearTimeout(handle.timer);
    const deadline = deadlineForVerificationWait(handle.diagnostics);
    const delay = Math.max(0, deadline - performance.now());
    handle.timer = setTimeout(() => {
      const timed = verificationWaitTimedOut(handle.diagnostics, performance.now());
      handle.diagnostics = timed;
      handle.onDiagnostics?.(timed);
      this.verificationWaiters.delete(handle.waiterKey);
      handle.reject(new Error(timed.error ?? "Verification wait timed out"));
    }, delay);
  }

  private resolveVerificationWaiter(envelope: WsServerEnvelope): void {
    const stepId = String(envelope.payload.step_id ?? "");
    const taskId = String(envelope.task_id ?? "");
    const waiterKey = verificationWaiterKey(taskId, stepId);
    const result: VerificationResult = {
      step_id: stepId,
      status: envelope.payload.status as VerificationResult["status"],
      message: String(envelope.payload.message ?? ""),
      details: (envelope.payload.details as Record<string, unknown>) ?? {},
    };

    const handle = this.verificationWaiters.get(waiterKey);
    if (!handle) {
      this.pendingVerificationResults.set(waiterKey, result);
      return;
    }

    clearTimeout(handle.timer);
    handle.diagnostics = applyVerificationWaitEvent(handle.diagnostics, {
      type: "verification_result",
      stepId,
      result,
      atMs: performance.now(),
    });
    handle.onDiagnostics?.(handle.diagnostics);
    this.verificationWaiters.delete(waiterKey);

    handle.resolve(result);
  }

  private rejectAllVerificationWaiters(err: Error): void {
    for (const [, handle] of this.verificationWaiters) {
      clearTimeout(handle.timer);
      handle.reject(err);
    }
    this.verificationWaiters.clear();
  }
}

export async function connectSwifyWs(
  sessionId: string,
): Promise<SwifyWsClient> {
  const client = new SwifyWsClient();
  await client.connect(sessionId);
  return client;
}

export { VERIFICATION_ACK_TIMEOUT_MS, VERIFICATION_ACTIVE_TIMEOUT_MS };
