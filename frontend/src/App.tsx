import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, advanceTask, checkBackendHealth, createSession, observeScreen } from "./api/rest";
import { GuideDebugPanel } from "./components/GuideDebugPanel";
import { GuidancePayload, ScreenCaptureMeta, TaskStep, TargetBounds } from "./api/types";
import { connectSwifyWs, SwifyWsClient } from "./api/ws";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { register, unregister } from "@tauri-apps/plugin-global-shortcut";
import { GuideOverlay } from "./components/GuideOverlay";
import {
  SwifyCommandBar,
  type GuideProgress,
  type SwifyCommandBarMode,
} from "./components/swify/SwifyCommandBar";
import { CAPTURE_TEST_SHORTCUT, STEP_COMPLETE_SHORTCUT } from "./lib/activationConfig";
import { bindActivationToggle } from "./lib/activationShortcut";
import {
  captureForVerification,
  verificationCaptureLabel,
  type MonitorCapture,
} from "./lib/capture";
import { narrateInstruction, resetNarration } from "./lib/narrate";
import { isFullScreenTarget } from "./lib/coordinates";
import { configureOverlayWindow, targetToCssRect, type CssRect } from "./lib/overlayWindow";
import { attachTaskWsHandlers, guideFromTaskState, submitGoal } from "./lib/taskFlow";
import { formatError } from "./lib/errors";
import { captureTaskFrame } from "./lib/taskFrame";
import { usePeriodicStepVerification } from "./lib/guidanceVerification";
import {
  canStartVerification,
  commitCompletion,
  completionKey,
  createStepLifecycleState,
  isCompletionCommitted,
  type StepLifecycleState,
} from "./lib/stepLifecycle";
import {
  getGuideDiagnostics,
  logStepLifecycle,
  patchGuideDiagnostics,
  subscribeGuideDiagnostics,
} from "./lib/guideDiagnostics";
import {
  bindDebugToggleShortcut,
  isSwifyDebugUi,
  subscribeDebugToggle,
} from "./lib/swifyDebug";
import { toUserFacingError, userFacingErrorFromMessage } from "./lib/userMessages";
import {
  beginOverlayInputSession,
  endOverlayInputSession,
  focusOverlayWindow,
  isOverlayInputSessionActive,
  registerOverlayInteractiveRegion,
  startOverlayPointerPolicy,
  syncOverlayClickThrough,
} from "./lib/overlayPointerPolicy";

import "./styles/swify-tokens.css";
import "./App.css";

const DEFAULT_TUTOR_ACK = "I'll walk you through it.";
const COMPLETE_DISMISS_MS = 3200;

function stepProgressFromGuide(
  steps: TaskStep[],
  guide: GuidancePayload,
): GuideProgress | null {
  const step = steps.find((s) => s.id === guide.step_id);
  if (!step) return null;
  const total = steps.length;
  const stepNumber = step.index >= 0 ? step.index + 1 : steps.indexOf(step) + 1;
  return {
    stepNumber: Math.min(stepNumber, total),
    stepTotal: total,
    instruction: guide.instruction,
  };
}

function App() {
  const wsRef = useRef<SwifyWsClient | null>(null);
  const sessionIdRef = useRef<string | null>(null);
  const taskIdRef = useRef<string | null>(null);
  const stepIdRef = useRef<string | null>(null);
  const busyRef = useRef(false);
  const completedRef = useRef(false);
  const advancingStepKeyRef = useRef<string | null>(null);
  const stepLifecycleRef = useRef<StepLifecycleState>(createStepLifecycleState());
  const lastPollNudgeRef = useRef<string | null>(null);
  const inputModeRef = useRef(false);
  const taskStepsRef = useRef<TaskStep[]>([]);
  const respondingTimerRef = useRef<number | null>(null);
  const commandBarRef = useRef<HTMLDivElement>(null);
  const debugPanelRef = useRef<HTMLDivElement>(null);

  const [instruction, setInstruction] = useState<string | null>(null);
  const [target, setTarget] = useState<TargetBounds | null>(null);
  const [stepId, setStepId] = useState<string | null>(null);
  const [action, setAction] = useState<string | null>(null);
  const [overlayVisible, setOverlayVisible] = useState(false);
  const [taskCompleted, setTaskCompleted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [cssTarget, setCssTarget] = useState<CssRect | null>(null);
  const [screenMeta, setScreenMeta] = useState<ScreenCaptureMeta | null>(null);
  const screenMetaRef = useRef<ScreenCaptureMeta | null>(null);
  const [overlayViewport, setOverlayViewport] = useState({ width: 1280, height: 800 });
  const [understandingSource, setUnderstandingSource] = useState<string | null>(null);
  const [capturePreview, setCapturePreview] = useState<MonitorCapture | null>(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [debugUiOpen, setDebugUiOpen] = useState(() => isSwifyDebugUi());

  const [barMode, setBarMode] = useState<SwifyCommandBarMode>("closed");
  const [tutorLine, setTutorLine] = useState<string | null>(null);
  const [guideProgress, setGuideProgress] = useState<GuideProgress | null>(null);
  const [userError, setUserError] = useState<string | null>(null);
  const [lastGoal, setLastGoal] = useState<string | null>(null);

  const clearRespondingTimer = useCallback(() => {
    if (respondingTimerRef.current !== null) {
      window.clearTimeout(respondingTimerRef.current);
      respondingTimerRef.current = null;
    }
  }, []);

  const enterGuidanceOverlay = useCallback((progress: GuideProgress | null) => {
    clearRespondingTimer();
    setTutorLine(null);
    if (progress) setGuideProgress(progress);
    setBarMode("closed");
  }, [clearRespondingTimer]);

  const applyGuide = useCallback(
    (guide: GuidancePayload, options?: { updateBar?: boolean }) => {
      const updateBar = options?.updateBar ?? true;
      const tid = taskIdRef.current;
      if (guide.task_id && tid && guide.task_id !== tid) {
        logStepLifecycle(`ignore guide task mismatch ${guide.task_id}`);
        return;
      }
      if (tid && isCompletionCommitted(stepLifecycleRef.current, tid, guide.step_id)) {
        logStepLifecycle(`ignore guide committed step ${guide.step_id}`);
        return;
      }
      setStepId(guide.step_id);
      stepIdRef.current = guide.step_id;
      if (tid) {
        stepLifecycleRef.current.guideTaskId = tid;
        stepLifecycleRef.current.guideStepId = guide.step_id;
        stepLifecycleRef.current.activeCompletionKey = completionKey(tid, guide.step_id);
        stepLifecycleRef.current.guideFrameRef = guide.frame_ref ?? null;
        lastPollNudgeRef.current = null;
      }
      setInstruction(guide.instruction);
      const screenFrame = screenMetaRef.current?.frame_ref?.trim() || "";
      const guideFrame = guide.frame_ref?.trim() || "";
      const frameMismatch =
        Boolean(guideFrame && screenFrame && guideFrame !== screenFrame);
      const nextTarget =
        frameMismatch
          ? null
          : guide.target && screenMetaRef.current && isFullScreenTarget(guide.target, screenMetaRef.current)
            ? null
            : guide.target;
      setTarget(nextTarget);

      patchGuideDiagnostics({
        stepId: guide.step_id,
        backendTarget: guide.target,
      });

      setAction(guide.action ?? null);
      setOverlayVisible(true);
      setTaskCompleted(false);
      completedRef.current = false;

      const progress = stepProgressFromGuide(taskStepsRef.current, guide);
      if (progress) setGuideProgress(progress);
      if (updateBar) enterGuidanceOverlay(progress);

      narrateInstruction(guide.step_id, guide.instruction);
    },
    [enterGuidanceOverlay],
  );

  const reportError = useCallback((message: string, err?: unknown) => {
    console.error(message, err);
    patchGuideDiagnostics({ lastError: message });
    setUserError(err !== undefined ? toUserFacingError(err) : userFacingErrorFromMessage(message));
    setBarMode("error");
  }, []);

  const pointerPolicyState = useCallback(
    () => ({
      inputSession:
        isOverlayInputSessionActive() ||
        inputModeRef.current ||
        barMode === "input",
      selectiveIslands:
        debugUiOpen || barMode === "error" || barMode === "complete",
    }),
    [barMode, debugUiOpen],
  );

  const closeInputMode = useCallback(() => {
    inputModeRef.current = false;
    endOverlayInputSession();
    if (barMode === "input") {
      setBarMode("closed");
    }
    void syncOverlayClickThrough({
      inputSession: false,
      selectiveIslands:
        debugUiOpen || barMode === "error" || barMode === "complete",
    });
  }, [barMode, debugUiOpen]);

  const openInputMode = useCallback(async () => {
    if (busyRef.current) return;

    if (!sessionReady) {
      setUserError("I'm still getting ready. Give me a moment, then try again.");
      setBarMode("error");
      return;
    }

    if (taskIdRef.current && !completedRef.current) {
      setUserError("Let's finish this lesson first — I'll be right back when you're done.");
      setBarMode("error");
      return;
    }

    setUserError(null);
    inputModeRef.current = true;
    beginOverlayInputSession();
    setBarMode("input");
    await focusOverlayWindow();
  }, [sessionReady]);

  const toggleInputMode = useCallback(async () => {
    if (busyRef.current) return;
    if (inputModeRef.current) {
      closeInputMode();
      return;
    }
    await openInputMode();
  }, [closeInputMode, openInputMode]);

  const scheduleRespondingThenGuide = useCallback(
    (_line: string, progress: GuideProgress | null) => {
      clearRespondingTimer();
      setTutorLine(null);
      enterGuidanceOverlay(progress);
    },
    [clearRespondingTimer, enterGuidanceOverlay],
  );

  const handleSubmitGoal = useCallback(
    async (text: string) => {
      const sessionId = sessionIdRef.current;
      const ws = wsRef.current;
      if (!sessionId || !ws) {
        reportError("Not connected to Swify yet");
        return;
      }
      if (busyRef.current) return;

      setBusy(true);
      busyRef.current = true;
      setUserError(null);
      setLastGoal(text);
      setBarMode("closed");

      try {
        inputModeRef.current = false;
        endOverlayInputSession();

        const result = await submitGoal(sessionId, text);
        if (result.screen) {
          screenMetaRef.current = result.screen;
          setScreenMeta(result.screen);
        }

        patchGuideDiagnostics({ taskId: result.taskId });
        logStepLifecycle("task created + screen uploaded + started");

        taskIdRef.current = result.taskId;
        taskStepsRef.current = result.started.steps ?? result.created.steps ?? [];
        setActiveTaskId(result.taskId);
        completedRef.current = false;
        setTaskCompleted(false);

        const tutorAck =
          result.started.tutor_response?.trim() || DEFAULT_TUTOR_ACK;

        let progress: GuideProgress | null = null;
        if (result.initialGuide) {
          progress = stepProgressFromGuide(taskStepsRef.current, result.initialGuide);
          applyGuide(result.initialGuide, { updateBar: false });
          scheduleRespondingThenGuide(tutorAck, progress);
        } else {
          scheduleRespondingThenGuide(tutorAck, null);
        }
      } catch (err) {
        reportError(formatError(err), err);
        await openInputMode();
      } finally {
        setBusy(false);
        busyRef.current = false;
      }
    },
    [applyGuide, openInputMode, reportError, scheduleRespondingThenGuide],
  );

  useEffect(() => {
    inputModeRef.current = barMode === "input";
  }, [barMode]);

  useEffect(() => {
    const unregisterBar = registerOverlayInteractiveRegion(() => {
      const interactiveBar =
        barMode === "input" || barMode === "error" || barMode === "complete";
      if (!interactiveBar) return null;
      return commandBarRef.current?.getBoundingClientRect() ?? null;
    });
    const unregisterDebug = registerOverlayInteractiveRegion(() =>
      debugUiOpen ? debugPanelRef.current?.getBoundingClientRect() ?? null : null,
    );
    return () => {
      unregisterBar();
      unregisterDebug();
    };
  }, [barMode, debugUiOpen]);

  useEffect(() => {
    return startOverlayPointerPolicy(pointerPolicyState);
  }, [pointerPolicyState]);

  useEffect(() => {
    return subscribeGuideDiagnostics(() => {
      setUnderstandingSource(getGuideDiagnostics().understandingSource);
    });
  }, []);

  useEffect(() => {
    const remove = bindDebugToggleShortcut();
    const unsub = subscribeDebugToggle(() => setDebugUiOpen(isSwifyDebugUi()));
    return () => {
      remove();
      unsub();
    };
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      try {
        await checkBackendHealth();
        const session = await createSession();
        if (cancelled) return;
        sessionIdRef.current = session.id;

        const ws = await connectSwifyWs(session.id);
        if (cancelled) {
          ws.close();
          return;
        }
        wsRef.current = ws;

        ws.on("guide", (envelope) => {
          logStepLifecycle(`ws guide step=${String(envelope.payload.step_id ?? "")}`);
        });
        ws.on("verification_result", (envelope) => {
          logStepLifecycle(
            `ws verification_result status=${String(envelope.payload.status ?? "")}`,
          );
        });
        ws.on("step_completed", () => {
          logStepLifecycle("ws step_completed");
        });
        ws.on("next_step", (envelope) => {
          logStepLifecycle(`ws next_step id=${String(envelope.payload.step_id ?? "")}`);
        });

        attachTaskWsHandlers(ws, {
          onGuide: (guide) => {
            applyGuide(guide);
          },
          onTaskCompleted: () => {
            setTaskCompleted(true);
            completedRef.current = true;
            setActiveTaskId(null);
            setOverlayVisible(false);
            resetNarration();
            setGuideProgress(null);
            setBarMode("complete");
            window.setTimeout(() => {
              if (completedRef.current) setBarMode("closed");
            }, COMPLETE_DISMISS_MS);
          },
          onError: (message) => reportError(message),
        });

        setSessionReady(true);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError) {
          reportError(`API error (${err.status}): ${err.message}`, err);
        } else if (err instanceof Error) {
          reportError(err.message, err);
        } else {
          reportError("Failed to connect to Swify backend", err);
        }
      }
    }

    bootstrap();

    return () => {
      cancelled = true;
      wsRef.current?.close();
      wsRef.current = null;
      resetNarration();
      clearRespondingTimer();
    };
  }, [applyGuide, clearRespondingTimer, reportError]);

  useEffect(() => {
    busyRef.current = busy;
  }, [busy]);

  useEffect(() => {
    const updateViewport = () => {
      setOverlayViewport({
        width: window.innerWidth,
        height: window.innerHeight,
      });
    };
    updateViewport();
    window.addEventListener("resize", updateViewport);
    return () => window.removeEventListener("resize", updateViewport);
  }, []);

  useEffect(() => {
    if (!target) {
      setCssTarget(null);
      return;
    }

    let cancelled = false;
    const screen = screenMetaRef.current;
    void targetToCssRect(target, screen)
      .then(({ rect, layout }) => {
        if (cancelled) return;
        setCssTarget(rect);
        patchGuideDiagnostics({
          overlayCssTarget: rect,
          layout,
          backendTarget: target,
        });
      })
      .catch((err) => {
        console.error("Failed to place highlight", err);
        if (!cancelled) setCssTarget(target);
      });

    return () => {
      cancelled = true;
    };
  }, [target, screenMeta]);

  const runCaptureTest = useCallback(async () => {
    if (!isTauri() || busyRef.current || inputModeRef.current) return;
    if (!isSwifyDebugUi()) return;

    setBusy(true);
    busyRef.current = true;
    try {
      const shot = await captureForVerification();
      if (shot) {
        setCapturePreview(shot);
        console.info("Swify debug capture:", verificationCaptureLabel(shot));
      }
    } catch (err) {
      reportError(formatError(err), err);
    } finally {
      setBusy(false);
      busyRef.current = false;
    }
  }, [reportError]);

  const completeStep = useCallback(async (options?: {
    trigger?: "shortcut" | "address_focus" | "poll";
    softFail?: boolean;
  }) => {
    const taskId = taskIdRef.current;
    const currentStepId = stepIdRef.current;
    const ws = wsRef.current;

    if (!taskId || !currentStepId || !ws) return;
    if (busyRef.current || completedRef.current || inputModeRef.current) return;

    const lc = stepLifecycleRef.current;
    const key = completionKey(taskId, currentStepId);
    if (isCompletionCommitted(lc, taskId, currentStepId)) {
      logStepLifecycle(`verify skipped committed key=${key}`);
      return;
    }
    if (!canStartVerification(lc, taskId, currentStepId)) {
      logStepLifecycle(`verify skipped in-flight key=${key}`);
      return;
    }
    lc.verificationInFlightKey = key;

    setBusy(true);
    busyRef.current = true;
    setUserError(null);
    if (!options?.softFail) {
      setBarMode("closed");
    }

    const verifyStartedAt = performance.now();

    try {
      const postActionFrame = await captureTaskFrame();
      const verificationCapturedAt = new Date().toISOString();
      if (postActionFrame) {
        screenMetaRef.current = postActionFrame.screen;
        setScreenMeta(postActionFrame.screen);
        await observeScreen(taskId, postActionFrame.screen);
        patchGuideDiagnostics({
          verificationFrameRef: postActionFrame.frameRef,
          verificationFrameCapturedAt: verificationCapturedAt,
        });
      }

      let addressBarFocused = false;
      if (isTauri()) {
        try {
          addressBarFocused = await invoke<boolean>("safari_address_field_focused");
        } catch {
          addressBarFocused = false;
        }
      }

      logStepLifecycle(
        `verify step=${currentStepId} trigger=${options?.trigger ?? "shortcut"} ax=${addressBarFocused}`,
      );

      const resultPromise = ws.waitForVerificationResult(taskId, currentStepId, {
        onDiagnostics: (diag) => {
          patchGuideDiagnostics({
            verificationWait: {
              phase: diag.phase,
              ackAtMs: diag.ackAtMs,
              settledAtMs: diag.settledAtMs,
              timeoutMs: diag.timeoutMs,
              error: diag.error,
            },
          });
        },
      });

      ws.sendUserAction(taskId, currentStepId);
      ws.sendVerificationRequest(taskId, currentStepId, {
        address_bar_focused: addressBarFocused,
        verification_frame_captured_at: verificationCapturedAt,
        user_confirmed_step: options?.trigger === "shortcut",
      });

      if (isSwifyDebugUi()) {
        const verifyShot = await captureForVerification();
        if (verifyShot) {
          console.info("Verification capture:", verificationCaptureLabel(verifyShot));
        }
      }

      const result = await resultPromise;
      if (result.status !== "passed") {
        const msg = result.message || "Verification failed";
        if (options?.softFail) {
          logStepLifecycle(`verify soft-fail step=${currentStepId}: ${msg}`);
          setInstruction(msg);
          setGuideProgress((prev) =>
            prev
              ? { ...prev, instruction: msg }
              : {
                  stepNumber: 1,
                  stepTotal: taskStepsRef.current.length || 1,
                  instruction: msg,
                },
          );
          return;
        }
        throw new Error(msg);
      }

      logStepLifecycle(
        `verified in ${Math.round(performance.now() - verifyStartedAt)}ms — advancing`,
      );

      const advanceKey = `${taskId}:${currentStepId}`;
      if (advancingStepKeyRef.current === advanceKey) {
        logStepLifecycle(`advance skipped duplicate key=${advanceKey}`);
        return;
      }
      if (isCompletionCommitted(lc, taskId, currentStepId)) {
        logStepLifecycle(`advance skipped already committed key=${advanceKey}`);
        return;
      }
      advancingStepKeyRef.current = advanceKey;
      lc.advanceInFlightKey = advanceKey;

      const nextState = await advanceTask(taskId);
      advancingStepKeyRef.current = null;
      lc.advanceInFlightKey = null;
      commitCompletion(lc, taskId, currentStepId);
      if (nextState.steps?.length) {
        taskStepsRef.current = nextState.steps;
      }

      if (nextState.status === "completed") {
        advancingStepKeyRef.current = null;
        setTaskCompleted(true);
        completedRef.current = true;
        setActiveTaskId(null);
        setOverlayVisible(false);
        resetNarration();
        setGuideProgress(null);
        setBarMode("complete");
        window.setTimeout(() => {
          if (completedRef.current) setBarMode("closed");
        }, COMPLETE_DISMISS_MS);
        return;
      }

      const nextGuide = guideFromTaskState(nextState);
      if (nextGuide) {
        applyGuide(nextGuide);
      }
    } catch (err) {
      advancingStepKeyRef.current = null;
      stepLifecycleRef.current.verificationInFlightKey = null;
      stepLifecycleRef.current.advanceInFlightKey = null;
      if (options?.softFail) {
        const msg =
          err instanceof Error ? err.message : "Still working on this step — try again.";
        setInstruction(msg);
        setGuideProgress((prev) =>
          prev
            ? { ...prev, instruction: msg }
            : {
                stepNumber: 1,
                stepTotal: taskStepsRef.current.length || 1,
                instruction: msg,
              },
        );
      } else if (err instanceof ApiError) {
        reportError(`API error (${err.status}): ${err.message}`, err);
      } else if (err instanceof Error) {
        reportError(err.message, err);
      } else {
        reportError("Step completion failed", err);
      }
    } finally {
      stepLifecycleRef.current.verificationInFlightKey = null;
      setBusy(false);
      busyRef.current = false;
    }
  }, [applyGuide, reportError]);

  const autoVerifyEnabled =
    Boolean(activeTaskId) &&
    !taskCompleted &&
    barMode !== "input" &&
    overlayVisible &&
    Boolean(target);

  usePeriodicStepVerification(
    autoVerifyEnabled,
    activeTaskId,
    stepId,
    useCallback((message) => {
      if (lastPollNudgeRef.current === message) return;
      lastPollNudgeRef.current = message;
      setInstruction(message);
      setGuideProgress((prev) =>
        prev
          ? { ...prev, instruction: message }
          : {
              stepNumber: 1,
              stepTotal: taskStepsRef.current.length || 1,
              instruction: message,
            },
      );
    }, []),
    useCallback(() => {
      void completeStep({ trigger: "poll", softFail: true });
    }, [completeStep]),
    useCallback(() => {
      const tid = taskIdRef.current;
      const sid = stepIdRef.current;
      if (!tid || !sid) return false;
      const lc = stepLifecycleRef.current;
      return (
        !completedRef.current &&
        !busyRef.current &&
        canStartVerification(lc, tid, sid)
      );
    }, []),
  );

  useEffect(() => {
    let active = true;
    let removeActivation: (() => void) | undefined;

    async function bindActivation() {
      if (isTauri()) {
        try {
          await configureOverlayWindow();
        } catch (err) {
          console.error("Failed to configure overlay window", err);
        }
        if (!active) return;
      }

      removeActivation = await bindActivationToggle(() => {
        void toggleInputMode();
      });
    }

    void bindActivation();

    return () => {
      active = false;
      removeActivation?.();
    };
  }, [toggleInputMode]);

  useEffect(() => {
    if (!activeTaskId || taskCompleted || barMode === "input") {
      return;
    }

    let removeKeyListener: (() => void) | undefined;

    async function bindTaskShortcuts() {
      if (isTauri()) {
        await register(STEP_COMPLETE_SHORTCUT, (event) => {
          if (event.state === "Pressed") {
            void completeStep({ trigger: "shortcut" });
          }
        });
        await register(CAPTURE_TEST_SHORTCUT, (event) => {
          if (event.state === "Pressed") {
            void runCaptureTest();
          }
        });
        return;
      }

      function onKeyDown(event: KeyboardEvent) {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        if (event.code !== "Space" && event.key !== " ") return;
        if (event.repeat) return;
        event.preventDefault();
        void completeStep({ trigger: "shortcut" });
      }

      window.addEventListener("keydown", onKeyDown);
      removeKeyListener = () => window.removeEventListener("keydown", onKeyDown);
    }

    void bindTaskShortcuts();

    return () => {
      removeKeyListener?.();
      if (isTauri()) {
        void unregister(STEP_COMPLETE_SHORTCUT).catch(() => undefined);
        void unregister(CAPTURE_TEST_SHORTCUT).catch(() => undefined);
      }
    };
  }, [activeTaskId, taskCompleted, barMode, completeStep, runCaptureTest]);

  useEffect(() => {
    if (barMode !== "input") return;

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        closeInputMode();
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [closeInputMode, barMode]);

  const commandBarMode: SwifyCommandBarMode =
    barMode === "input"
      ? "input"
      : barMode === "error"
        ? "error"
        : barMode === "complete"
          ? "complete"
          : "closed";

  return (
    <div className="app-root">
      <SwifyCommandBar
        ref={commandBarRef}
        mode={commandBarMode}
        busy={busy}
        tutorLine={tutorLine}
        guidance={guideProgress}
        errorMessage={userError}
        onSubmitGoal={(text) => {
          void handleSubmitGoal(text);
        }}
        onDismiss={() => {
          setUserError(null);
          setBarMode("closed");
        }}
        onRetry={() => {
          setUserError(null);
          if (lastGoal) {
            void handleSubmitGoal(lastGoal);
          } else {
            void openInputMode();
          }
        }}
      />

      {debugUiOpen && (
        <GuideDebugPanel
          ref={debugPanelRef}
          taskId={activeTaskId}
          capturePreview={capturePreview}
        />
      )}

      <GuideOverlay
        visible={overlayVisible && !taskCompleted}
        instruction={instruction}
        target={cssTarget}
        stepId={stepId}
        action={action}
        viewportWidth={overlayViewport.width}
        viewportHeight={overlayViewport.height}
        showDebug={debugUiOpen}
        debugInfo={
          screenMeta
            ? {
                backendTarget: target,
                cssTarget,
                captureWidth: screenMeta.display_width ?? 0,
                captureHeight: screenMeta.display_height ?? 0,
                scaleFactor: screenMeta.scale_factor ?? 1,
                source: understandingSource,
              }
            : null
        }
      />
    </div>
  );
}

export default App;
