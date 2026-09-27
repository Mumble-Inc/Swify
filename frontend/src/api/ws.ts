import {
  VerificationResult,
  wsBaseUrl,
  WsClientMessage,
  WsServerEnvelope,
} from "./types";

export type WsHandler = (envelope: WsServerEnvelope) => void;

export class SwifyWsClient {
  private ws: WebSocket | null = null;
  private handlers = new Map<string, Set<WsHandler>>();
  private verificationWaiters = new Map<
    string,
    {
      resolve: (result: VerificationResult) => void;
      reject: (err: Error) => void;
      timer: ReturnType<typeof setTimeout>;
    }
  >();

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

  waitForVerificationResult(
    stepId: string,
    timeoutMs = 15_000,
  ): Promise<VerificationResult> {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.verificationWaiters.delete(stepId);
        reject(new Error("Timed out waiting for verification_result"));
      }, timeoutMs);

      this.verificationWaiters.set(stepId, { resolve, reject, timer });
    });
  }

  close(): void {
    this.rejectAllVerificationWaiters(new Error("WebSocket closed by client"));
    this.ws?.close();
    this.ws = null;
    this.handlers.clear();
  }

  private emit(type: string, envelope: WsServerEnvelope): void {
    const set = this.handlers.get(type);
    if (!set) return;
    for (const handler of set) {
      handler(envelope);
    }
  }

  private resolveVerificationWaiter(envelope: WsServerEnvelope): void {
    const stepId = String(envelope.payload.step_id ?? "");
    const waiter = this.verificationWaiters.get(stepId);
    if (!waiter) return;

    clearTimeout(waiter.timer);
    this.verificationWaiters.delete(stepId);

    const result: VerificationResult = {
      step_id: stepId,
      status: envelope.payload.status as VerificationResult["status"],
      message: String(envelope.payload.message ?? ""),
      details: (envelope.payload.details as Record<string, unknown>) ?? {},
    };
    waiter.resolve(result);
  }

  private rejectAllVerificationWaiters(err: Error): void {
    for (const [, waiter] of this.verificationWaiters) {
      clearTimeout(waiter.timer);
      waiter.reject(err);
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
