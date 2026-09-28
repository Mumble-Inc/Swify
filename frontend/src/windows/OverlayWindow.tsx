import { AnimatePresence } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { ApiError, createSession, startLesson, waitForHealth } from "../api/client";
import { SwifySocket } from "../api/socket";
import type { DisplayInfo, Guide, ObservationRequest, ServerEvent, TaskState } from "../api/types";
import { InstructionCard } from "../components/InstructionCard";
import { TargetHighlight, type HighlightState } from "../components/TargetHighlight";
import { isDrawableRect, targetToCssRect, type CssRect } from "../lib/coordinates";
import { placeCard, type Placement } from "../lib/placement";
import { startupProblem } from "../lib/messages";
import {
  hideCommandBar,
  hideOverlay,
  showCommandBar,
} from "../platform/tauri";
import { CaptureError, takeSnapshot, watchFocus, type FocusWatcher } from "../platform/observer";
import {
  onCancel,
  onGoalSubmitted,
  publishStatus,
  type CommandStatus,
} from "../lib/windowBus";
import "./OverlayWindow.css";

/**
 * The guidance surface, and the only part of the client that talks to the backend.
 *
 * It holds no task state of its own: `guide`, `verification` and `task_*` events are
 * rendered as they arrive. There is no local step counter, no advance call, and no
 * completion bookkeeping.
 */

type Session = {
  id: string;
  socket: SwifySocket;
};

const COMPLETION_LINGER_MS = 2600;

type Props = {
  activation?: Promise<string | null>;
};

export function OverlayWindow({ activation }: Props = {}) {
  const [guide, setGuide] = useState<Guide | null>(null);
  const [highlightState, setHighlightState] = useState<HighlightState>("acquiring");
  const [placement, setPlacement] = useState<Placement | null>(null);
  const [viewport, setViewport] = useState({
    width: window.innerWidth,
    height: window.innerHeight,
  });
  const [problem, setProblem] = useState<string | null>(null);

  const sessionRef = useRef<Session | null>(null);
  const taskIdRef = useRef<string | null>(null);
  const stepIdRef = useRef<string | null>(null);
  const watcherRef = useRef<FocusWatcher | null>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const completionTimerRef = useRef<number | undefined>(undefined);

  const status = useCallback((next: CommandStatus) => {
    void publishStatus(next);
  }, []);

  const stopWatching = useCallback(() => {
    watcherRef.current?.stop();
    watcherRef.current = null;
  }, []);

  const sendSnapshot = useCallback(async (request?: ObservationRequest) => {
    const session = sessionRef.current;
    const taskId = taskIdRef.current;
    if (!session || !taskId) return;
    try {
      const payload = await takeSnapshot(stepIdRef.current, {
        needFrame: Boolean(request?.need_frame),
      });
      session.socket.sendObservation(taskId, payload);
    } catch (error) {
      const message =
        error instanceof CaptureError
          ? error.message
          : "I couldn't read the screen. Keep the app visible and try again.";
      setProblem(message);
      status({ state: "error", message });
      void showCommandBar();
    }
  }, [status]);

  const startWatching = useCallback(() => {
    if (watcherRef.current) return;
    watcherRef.current = watchFocus(
      () => stepIdRef.current,
      (payload) => {
        const session = sessionRef.current;
        const taskId = taskIdRef.current;
        if (session && taskId) {
          session.socket.sendObservation(taskId, payload);
        }
      },
    );
  }, []);

  const endLesson = useCallback(() => {
    stopWatching();
    taskIdRef.current = null;
    stepIdRef.current = null;
    setGuide(null);
    setPlacement(null);
    void hideOverlay();
  }, [stopWatching]);

  const handleEvent = useCallback(
    (event: ServerEvent) => {
      switch (event.type) {
        case "guide": {
          const payload = event.payload;
          stepIdRef.current = payload.step_id;
          setGuide(payload);
          setHighlightState("acquiring");
          setProblem(null);
          window.setTimeout(() => setHighlightState("waiting"), 260);
          startWatching();
          status({
            state: payload.target_found ? "guiding" : "error",
            message: payload.instruction,
            stepNumber: payload.step_number,
            stepTotal: payload.step_total,
            canStop: true,
          });
          break;
        }

        case "observation_request":
          void sendSnapshot(event.payload);
          break;

        case "step_completed":
          setHighlightState("verified");
          break;

        case "task_completed": {
          stopWatching();
          setHighlightState("verified");
          status({ state: "completed", message: "Done — nicely handled." });
          completionTimerRef.current = window.setTimeout(
            endLesson,
            COMPLETION_LINGER_MS,
          );
          break;
        }

        case "task_failed": {
          const message = (event.payload as TaskState & { message: string }).message;
          stopWatching();
          taskIdRef.current = null;
          stepIdRef.current = null;
          setGuide(null);
          setProblem(message);
          status({ state: "error", message });
          void showCommandBar();
          break;
        }

        case "task_state":
          if (event.payload.phase === "analyzing" || event.payload.phase === "capturing") {
            status({
              state: "working",
              message: "Looking at the screen…",
              canStop: true,
            });
          }
          break;

        default:
          break;
      }
    },
    [endLesson, sendSnapshot, startWatching, status, stopWatching],
  );

  useEffect(() => {
    if (!activation) return;
    let cancelled = false;
    void activation.then((message) => {
      if (!cancelled && message) setProblem(message);
    });
    return () => {
      cancelled = true;
    };
  }, [activation]);

  useEffect(() => {
    let cancelled = false;

    async function connect() {
      try {
        await waitForHealth();
        const id = await createSession();
        if (cancelled) return;

        const socket = new SwifySocket(id);
        socket.on("*", handleEvent);
        socket.on("closed", () =>
          setProblem(
            "My connection dropped. Quit and reopen Swify to start a new session.",
          ),
        );
        await socket.connect();
        if (cancelled) {
          socket.close();
          return;
        }
        sessionRef.current = { id, socket };
        status({ state: "idle", message: "" });
      } catch (error) {
        if (cancelled) return;
        setProblem(startupProblem(error));
      }
    }

    void connect();

    return () => {
      cancelled = true;
      sessionRef.current?.socket.close();
      sessionRef.current = null;
      stopWatching();
      window.clearTimeout(completionTimerRef.current);
    };
  }, [handleEvent, status, stopWatching]);

  useEffect(() => {
    return onCancel(() => {
      const session = sessionRef.current;
      const taskId = taskIdRef.current;
      if (session && taskId) {
        session.socket.cancel(taskId);
      }
      endLesson();
      status({ state: "idle", message: "" });
    });
  }, [endLesson, status]);

  useEffect(() => {
    return onGoalSubmitted(async ({ goal }) => {
      const session = sessionRef.current;
      if (!session) {
        setProblem("I'm still starting up. Give me a moment, then ask me again.");
        return;
      }
      if (taskIdRef.current) {
        status({
          state: "error",
          message: "Let's finish this lesson first — or press Escape to stop it.",
          canStop: true,
        });
        return;
      }

      void hideCommandBar();
      setProblem(null);
      status({ state: "working", message: "Looking at the screen…", canStop: true });

      try {
        stepIdRef.current = null;
        const observation = await takeSnapshot(null);
        const task = await startLesson(session.id, goal, observation);
        taskIdRef.current = task.task_id;
      } catch (error) {
        const message =
          error instanceof CaptureError
            ? error.message
            : error instanceof ApiError && error.status === 0
              ? "I can't reach the Swify service. Quit and reopen Swify to try again."
              : "Something went wrong starting that lesson. Try asking me again.";
        setProblem(message);
        status({ state: "error", message });
        void showCommandBar();
      }
    });
  }, [status]);

  useEffect(() => {
    const onResize = () =>
      setViewport({ width: window.innerWidth, height: window.innerHeight });
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const rect: CssRect | null =
    guide?.target && guide.display
      ? targetToCssRect(guide.target, guide.display as DisplayInfo)
      : null;
  const drawable = rect && isDrawableRect(rect, viewport) ? rect : null;

  useLayoutEffect(() => {
    const node = cardRef.current;
    if (!guide || !node) {
      setPlacement(null);
      return;
    }
    const measure = () => {
      setPlacement(
        placeCard(
          drawable,
          { width: node.offsetWidth, height: node.offsetHeight },
          viewport,
        ),
      );
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, [guide, drawable?.x, drawable?.y, drawable?.width, drawable?.height, viewport]);

  const message = problem ?? (guide ? guide.instruction : null);
  const showCard = Boolean(message);

  return (
    <div className="overlay">
      {drawable && (
        <div
          className="overlay__scrim"
          style={{
            ["--hole-x" as string]: `${drawable.x + drawable.width / 2}px`,
            ["--hole-y" as string]: `${drawable.y + drawable.height / 2}px`,
            ["--hole-r" as string]: `${Math.max(drawable.width, drawable.height) * 0.9 + 80}px`,
          }}
          aria-hidden
        />
      )}

      <AnimatePresence>
        {drawable && (
          <TargetHighlight
            key={`${guide?.step_id}-${drawable.x}-${drawable.y}`}
            rect={drawable}
            state={highlightState}
          />
        )}
      </AnimatePresence>

      <AnimatePresence>
        {showCard && (
          <InstructionCard
            key={problem ? "problem" : guide?.step_id}
            ref={cardRef}
            instruction={message ?? ""}
            stepNumber={guide?.step_number ?? 1}
            stepTotal={guide?.step_total ?? 1}
            placement={placement}
            standalone={!drawable}
            mark={
              problem
                ? "problem"
                : highlightState === "verified"
                  ? "verified"
                  : "guiding"
            }
          />
        )}
      </AnimatePresence>
    </div>
  );
}
