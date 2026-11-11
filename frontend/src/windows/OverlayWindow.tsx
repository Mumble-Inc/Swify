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
import { TimeoutError, withTimeout } from "../lib/timeout";
import {
  attachLessonTask,
  permissionReport,
  prepareLessonTarget,
  hideCommandBar,
  hideOverlay,
  releaseLessonTarget,
  showCommandBar,
} from "../platform/tauri";
import { CaptureError, takeSnapshot, watchFocus, type FocusWatcher } from "../platform/observer";
import { observationStepIdForRequest } from "./observationStepId";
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
const SNAPSHOT_TIMEOUT_MS = 20_000;
const LESSON_FLOW_TIMEOUT_MS = 55_000;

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
  const [progress, setProgress] = useState<string | null>(null);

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
      const observationStepId = observationStepIdForRequest(request, stepIdRef.current);
      const payload = await takeSnapshot(observationStepId, {
        needFrame: Boolean(request?.need_frame),
        sessionId: session.id,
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
      () => sessionRef.current?.id ?? null,
    );
  }, []);

  const applyGuide = useCallback(
    (payload: Guide) => {
      stepIdRef.current = payload.step_id;
      setGuide(payload);
      setHighlightState("acquiring");
      setProgress(null);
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
    },
    [startWatching, status],
  );

  const endLesson = useCallback(() => {
    const session = sessionRef.current;
    if (session) {
      void releaseLessonTarget(session.id, taskIdRef.current);
    }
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
        case "guide":
          applyGuide(event.payload);
          break;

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
          const session = sessionRef.current;
          if (session) {
            void releaseLessonTarget(session.id, taskIdRef.current);
          }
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
    [applyGuide, endLesson, sendSnapshot, status, stopWatching],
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
      const session = sessionRef.current;
      if (session) {
        void releaseLessonTarget(session.id, taskIdRef.current);
      }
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
      setGuide(null);
      setProblem(null);
      setProgress("Getting ready…");
      status({ state: "working", message: "Getting ready…", canStop: true });

      try {
        await withTimeout(
          (async () => {
            const perms = await permissionReport();
            if (perms.accessibility === "denied") {
              throw new Error(
                "I need Accessibility access. Turn on Swify in System Settings → Privacy & Security → Accessibility, then try again.",
              );
            }

            stepIdRef.current = null;
            setProgress("Finding the app you're working in…");
            status({ state: "working", message: "Finding your app…", canStop: true });
            const bound = await prepareLessonTarget(session.id);
            if (!bound) {
              throw new Error(
                "I couldn't tell which app to watch. Click Safari (or your browser), then try again.",
              );
            }

            setProgress("Reading the screen…");
            status({ state: "working", message: "Reading the screen…", canStop: true });
            const observation = await withTimeout(
              takeSnapshot(null, { sessionId: session.id }),
              SNAPSHOT_TIMEOUT_MS,
              "Reading the screen took too long. Keep Safari visible and try again.",
            );

            setProgress("Planning your lesson…");
            status({ state: "working", message: "Planning…", canStop: true });
            const task = await startLesson(session.id, goal, observation);
            if (task.phase === "failed") {
              throw new Error(task.failure || "Something went wrong starting that lesson.");
            }
            taskIdRef.current = task.task_id;
            await attachLessonTask(session.id, task.task_id);
            if (task.current_guide) {
              applyGuide(task.current_guide);
            } else {
              setProgress("Almost there…");
            }
          })(),
          LESSON_FLOW_TIMEOUT_MS,
          "That took too long. Quit and reopen Swify, make sure Accessibility is on, then try again.",
        );
      } catch (error) {
        void releaseLessonTarget(session.id, taskIdRef.current);
        taskIdRef.current = null;
        stepIdRef.current = null;
        setProgress(null);
        const message =
          error instanceof CaptureError
            ? error.message
            : error instanceof TimeoutError
              ? error.message
              : error instanceof Error && error.message
                ? error.message
                : error instanceof ApiError && error.status === 0
                  ? "I can't reach the Swify service. Quit and reopen Swify to try again."
                  : error instanceof DOMException && error.name === "AbortError"
                    ? "Planning took too long. Try a simpler goal or reopen Swify."
                    : "Something went wrong starting that lesson. Try asking me again.";
        setProblem(message);
        status({ state: "error", message });
        void showCommandBar();
      }
    });
  }, [applyGuide, status]);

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

  const message = problem ?? progress ?? (guide ? guide.instruction : null);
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
