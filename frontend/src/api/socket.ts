import { wsUrl } from "./client";
import type { ServerEvent, ServerEventType } from "./types";
import type { ObservationPayload } from "../platform/observer";

/**
 * WebSocket client.
 *
 * It sends observations and dispatches server events. There is no `waitFor` helper
 * and no request/response pairing: the server decides progression, so the client has
 * nothing to await. That is what removes the previous two-phase verification timeout,
 * its waiter registry, and the duplicate-result bookkeeping around it.
 */

type Handler = (event: ServerEvent) => void;

export class SwifySocket {
  private socket: WebSocket | null = null;
  private handlers = new Map<string, Set<Handler>>();
  private closedByClient = false;
  private reconnectAttempt = 0;

  constructor(private readonly sessionId: string) {}

  connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      void wsUrl(this.sessionId).then((url) => {
        const socket = new WebSocket(url);
        this.socket = socket;

        socket.addEventListener("open", () => {
          this.reconnectAttempt = 0;
          resolve();
        });

        socket.addEventListener("message", (raw) => {
          let event: ServerEvent;
          try {
            event = JSON.parse(String(raw.data)) as ServerEvent;
          } catch {
            return;
          }
          this.emit(event.type, event);
          this.emit("*", event);
        });

        socket.addEventListener("error", () => {
          reject(new Error("could not reach Swify"));
        });

        socket.addEventListener("close", (event) => {
          if (this.closedByClient) return;
          if (event.code === 4404) {
            this.emit("closed", { type: "error", payload: { message: "session_expired" } });
            return;
          }
          this.scheduleReconnect();
        });
      }, reject);
    });
  }

  private scheduleReconnect(): void {
    // Exponential backoff to 8 s. The backend is local, so a drop usually means it
    // restarted and will be back shortly.
    this.reconnectAttempt += 1;
    const delay = Math.min(8000, 250 * 2 ** (this.reconnectAttempt - 1));
    this.emit("reconnecting", { type: "error", payload: { message: "reconnecting" } });
    setTimeout(() => {
      if (this.closedByClient) return;
      this.connect().catch(() => undefined);
    }, delay);
  }

  on(type: ServerEventType | "*" | "closed" | "reconnecting", handler: Handler): () => void {
    const set = this.handlers.get(type) ?? new Set<Handler>();
    set.add(handler);
    this.handlers.set(type, set);
    return () => set.delete(handler);
  }

  private emit(type: string, event: ServerEvent): void {
    for (const handler of this.handlers.get(type) ?? []) {
      handler(event);
    }
  }

  get connected(): boolean {
    return this.socket?.readyState === WebSocket.OPEN;
  }

  sendObservation(taskId: string, observation: ObservationPayload): void {
    this.send({ type: "observation", task_id: taskId, payload: observation });
  }

  cancel(taskId: string): void {
    this.send({ type: "cancel", task_id: taskId });
  }

  private send(message: Record<string, unknown>): void {
    if (this.socket?.readyState !== WebSocket.OPEN) return;
    this.socket.send(JSON.stringify(message));
  }

  close(): void {
    this.closedByClient = true;
    this.socket?.close();
    this.socket = null;
    this.handlers.clear();
  }
}
