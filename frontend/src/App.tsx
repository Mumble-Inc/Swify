import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, advanceTask, checkBackendHealth, createSession, observeScreen } from "./api/rest";
import { GuidancePayload, TargetBounds } from "./api/types";
import { connectSwifyWs, SwifyWsClient } from "./api/ws";
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { register, unregister } from "@tauri-apps/plugin-global-shortcut";
import { GoalInputPanel } from "./components/GoalInputPanel";
import { GuideOverlay } from "./components/GuideOverlay";
import {
  ACTIVATION_HINT,
  CAPTURE_TEST_SHORTCUT,
  STEP_COMPLETE_SHORTCUT,
} from "./lib/activationConfig";
import { bindActivationToggle } from "./lib/activationShortcut";
import {
  captureForVerification,
  verificationCaptureLabel,
  type MonitorCapture,
} from "./lib/capture";
import { narrateInstruction, resetNarration } from "./lib/narrate";
import { configureOverlayWindow, targetToCssRect, type CssRect } from "./lib/overlayWindow";
import { attachTaskWsHandlers, guideFromTaskState, submitGoal } from "./lib/taskFlow";
import { captureTaskFrame } from "./lib/taskFrame";

import "./App.css";



function App() {

  const wsRef = useRef<SwifyWsClient | null>(null);

  const sessionIdRef = useRef<string | null>(null);

  const taskIdRef = useRef<string | null>(null);

  const stepIdRef = useRef<string | null>(null);

  const busyRef = useRef(false);

  const completedRef = useRef(false);

  const inputModeRef = useRef(false);



  const [status, setStatus] = useState<string>("Starting…");

  const [error, setError] = useState<string | null>(null);

  const [instruction, setInstruction] = useState<string | null>(null);

  const [target, setTarget] = useState<TargetBounds | null>(null);

  const [stepId, setStepId] = useState<string | null>(null);

  const [action, setAction] = useState<string | null>(null);

  const [overlayVisible, setOverlayVisible] = useState(false);

  const [taskCompleted, setTaskCompleted] = useState(false);

  const [busy, setBusy] = useState(false);

  const [cssTarget, setCssTarget] = useState<CssRect | null>(null);

  const [capturePreview, setCapturePreview] = useState<MonitorCapture | null>(null);

  const [verificationCaptureNote, setVerificationCaptureNote] = useState<string | null>(
    null,
  );

  const [inputMode, setInputMode] = useState(false);

  const [sessionReady, setSessionReady] = useState(false);

  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);



  const applyGuide = useCallback((guide: GuidancePayload) => {

    setStepId(guide.step_id);

    stepIdRef.current = guide.step_id;

    setInstruction(guide.instruction);

    setTarget(guide.target);

    setAction(guide.action ?? null);

    setOverlayVisible(true);

    setTaskCompleted(false);

    completedRef.current = false;

    setVerificationCaptureNote(null);

    narrateInstruction(guide.step_id, guide.instruction);

  }, []);



  const reportError = useCallback((message: string, err?: unknown) => {

    console.error(message, err);

    setError(message);

    setStatus("Error");

  }, []);



  const setClickThrough = useCallback(async (ignore: boolean) => {

    if (!isTauri()) return;

    const win = getCurrentWindow();

    await win.setIgnoreCursorEvents(ignore);

    if (!ignore) {

      await win.setFocusable(true);

      await win.setFocus();

    }

  }, []);



  const closeInputMode = useCallback(async () => {

    inputModeRef.current = false;

    setInputMode(false);

    await setClickThrough(true);

    if (sessionReady && !taskIdRef.current) {

      setStatus(ACTIVATION_HINT);

    }

  }, [sessionReady, setClickThrough]);



  const openInputMode = useCallback(async () => {

    if (!sessionReady || busyRef.current) return;



    // TODO: UX decision — cancel/restart vs queue when user activates during an active task.

    if (taskIdRef.current && !completedRef.current) {

      setStatus("Finish the current task first (activation ignored).");

      return;

    }



    setError(null);

    inputModeRef.current = true;

    setInputMode(true);

    await setClickThrough(false);

    setStatus("Type your goal, then press Enter");

  }, [sessionReady, setClickThrough]);



  const toggleInputMode = useCallback(async () => {

    if (!sessionReady || busyRef.current) return;

    if (inputModeRef.current) {

      await closeInputMode();

      return;

    }

    await openInputMode();

  }, [closeInputMode, openInputMode, sessionReady]);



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

      setError(null);

      setStatus("Starting your task…");



      try {

        inputModeRef.current = false;

        setInputMode(false);

        await setClickThrough(true);



        const result = await submitGoal(sessionId, text);

        taskIdRef.current = result.taskId;
        setActiveTaskId(result.taskId);
        completedRef.current = false;
        setTaskCompleted(false);

        const scenario = result.started.scenario_id ?? result.created.scenario_id;
        const normalizedGoal = result.started.goal;
        const tutorLine = result.started.tutor_response?.trim();

        if (result.initialGuide) {

          applyGuide(result.initialGuide);

        }

        const scenarioNote = scenario ? ` (${scenario})` : "";
        setStatus(
          tutorLine
            ? `${tutorLine} — guiding${scenarioNote} — press Space to complete step`
            : `Guiding${scenarioNote}: ${normalizedGoal} — press Space to complete step`,
        );

      } catch (err) {

        if (err instanceof ApiError) {

          reportError(`API error (${err.status}): ${err.message}`, err);

        } else if (err instanceof Error) {

          reportError(err.message, err);

        } else {

          reportError("Could not start task", err);

        }

        await openInputMode();

      } finally {

        setBusy(false);

        busyRef.current = false;

      }

    },

    [applyGuide, openInputMode, reportError, setClickThrough],

  );



  useEffect(() => {

    inputModeRef.current = inputMode;

  }, [inputMode]);



  useEffect(() => {

    let cancelled = false;



    async function bootstrap() {

      try {

        setStatus("Checking backend…");

        await checkBackendHealth();

        setStatus("Creating session…");

        const session = await createSession();

        if (cancelled) return;

        sessionIdRef.current = session.id;



        setStatus("Connecting WebSocket…");

        const ws = await connectSwifyWs(session.id);

        if (cancelled) {

          ws.close();

          return;

        }

        wsRef.current = ws;



        attachTaskWsHandlers(ws, {

          onGuide: (guide) => {

            applyGuide(guide);

            setStatus("Guiding — press Space to complete step");

          },

          onTaskCompleted: () => {

            setTaskCompleted(true);

            completedRef.current = true;

            setActiveTaskId(null);

            setOverlayVisible(false);

            resetNarration();

            setStatus("Task completed");

          },

          onError: (message) => reportError(message),

        });



        setSessionReady(true);

        setStatus(ACTIVATION_HINT);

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

    };

  }, [applyGuide, reportError]);



  useEffect(() => {

    busyRef.current = busy;

  }, [busy]);



  useEffect(() => {

    if (!target) {

      setCssTarget(null);

      return;

    }



    let cancelled = false;

    void targetToCssRect(target)

      .then((rect) => {

        if (!cancelled) setCssTarget(rect);

      })

      .catch((err) => {

        console.error("Failed to place highlight", err);

        if (!cancelled) setCssTarget(target);

      });



    return () => {

      cancelled = true;

    };

  }, [target]);



  const runCaptureTest = useCallback(async () => {

    if (!isTauri() || busyRef.current || inputModeRef.current) return;

    setBusy(true);

    busyRef.current = true;

    setError(null);

    setStatus("Capturing for verification…");

    try {

      const shot = await captureForVerification();

      if (shot) {

        setCapturePreview(shot);

        const label = verificationCaptureLabel(shot);

        setVerificationCaptureNote(label);

        setStatus(`Test capture — ${label}`);

      } else {

        setStatus("Capture skipped (browser dev)");

      }

    } catch (err) {

      if (err instanceof Error) {

        reportError(err.message, err);

      } else {

        reportError("Screen capture failed", err);

      }

    } finally {

      setBusy(false);

      busyRef.current = false;

    }

  }, [reportError]);



  const completeStep = useCallback(async () => {

    const taskId = taskIdRef.current;

    const currentStepId = stepIdRef.current;

    const ws = wsRef.current;



    if (!taskId || !currentStepId || !ws) return;

    if (busyRef.current || completedRef.current || inputModeRef.current) return;



    setBusy(true);

    busyRef.current = true;

    setError(null);



    try {

      ws.sendUserAction(taskId, currentStepId);

      setStatus("Capturing for verification…");

      const verifyShot = await captureForVerification();

      if (verifyShot) {

        setVerificationCaptureNote(verificationCaptureLabel(verifyShot));

      }

      setStatus("Verifying step…");

      ws.sendVerificationRequest(taskId, currentStepId);



      const result = await ws.waitForVerificationResult(currentStepId);

      if (result.status !== "passed") {

        throw new Error(result.message || "Verification failed");

      }



      setStatus("Capturing screen for next step…");

      const nextFrame = await captureTaskFrame();
      if (nextFrame) {
        await observeScreen(taskId, nextFrame.screen);
      }

      setStatus("Advancing…");

      const nextState = await advanceTask(taskId);



      if (nextState.status === "completed") {

        setTaskCompleted(true);

        completedRef.current = true;

        setActiveTaskId(null);

        setOverlayVisible(false);

        resetNarration();

        setStatus("Task completed");

        return;

      }



      const nextGuide = guideFromTaskState(nextState);

      if (nextGuide) {

        applyGuide(nextGuide);

      }

      setStatus("Guiding — press Space to complete step");

    } catch (err) {

      if (err instanceof ApiError) {

        reportError(`API error (${err.status}): ${err.message}`, err);

      } else if (err instanceof Error) {

        reportError(err.message, err);

      } else {

        reportError("Step completion failed", err);

      }

    } finally {

      setBusy(false);

      busyRef.current = false;

    }

  }, [applyGuide, reportError]);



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

    if (!activeTaskId || taskCompleted || inputMode) {

      return;

    }



    let removeKeyListener: (() => void) | undefined;



    async function bindTaskShortcuts() {

      if (isTauri()) {

        await register(STEP_COMPLETE_SHORTCUT, (event) => {

          if (event.state === "Pressed") {

            void completeStep();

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

        void completeStep();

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

  }, [activeTaskId, taskCompleted, inputMode, completeStep, runCaptureTest]);



  useEffect(() => {

    if (!inputMode) return;



    function onKeyDown(event: KeyboardEvent) {

      if (event.key === "Escape") {

        event.preventDefault();

        void closeInputMode();

      }

    }



    window.addEventListener("keydown", onKeyDown);

    return () => window.removeEventListener("keydown", onKeyDown);

  }, [closeInputMode, inputMode]);



  return (

    <div className="app-root">

      <div className="app-status-chip">

        <p className="app-status">{busy ? "Working…" : status}</p>

        {error && (

          <p className="app-error" role="alert">

            {error}

          </p>

        )}

        {verificationCaptureNote && (

          <p className="verification-capture-note">{verificationCaptureNote}</p>

        )}

        {taskCompleted && (

          <p className="app-complete">All steps complete. Great job!</p>

        )}

        {isTauri() && !inputMode && (

          <p className="app-hint">{ACTIVATION_HINT} · F8 = test capture</p>

        )}

        {capturePreview && (

          <img

            className="capture-preview"

            alt="Primary monitor capture"

            src={`data:image/png;base64,${capturePreview.png_base64}`}

          />

        )}

      </div>

      <GoalInputPanel

        open={inputMode}

        busy={busy}

        onSubmitGoal={(text) => {

          void handleSubmitGoal(text);

        }}

        onCancel={() => {

          void closeInputMode();

        }}

      />

      <GuideOverlay

        visible={overlayVisible && !taskCompleted}

        instruction={instruction}

        target={cssTarget}

        stepId={stepId}

        action={action}

      />

    </div>

  );

}



export default App;

