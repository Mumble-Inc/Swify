import { FormEvent, forwardRef, useEffect, useRef } from "react";
import { AnimatePresence, motion } from "motion/react";
import { SwifyOrb, type SwifyOrbState } from "./SwifyOrb";
import "./SwifyCommandBar.css";

export const SWIFY_INPUT_PLACEHOLDER = "Ask Swify…";

export type SwifyCommandBarMode =
  | "closed"
  | "input"
  | "thinking"
  | "responding"
  | "guiding"
  | "error"
  | "complete";

export type GuideProgress = {
  stepNumber: number;
  stepTotal: number;
  instruction: string;
};

type SwifyCommandBarProps = {
  mode: SwifyCommandBarMode;
  busy?: boolean;
  tutorLine?: string | null;
  guidance?: GuideProgress | null;
  errorMessage?: string | null;
  onSubmitGoal: (text: string) => void;
  onDismiss: () => void;
  onRetry?: () => void;
};

function orbStateForMode(mode: SwifyCommandBarMode, busy: boolean): SwifyOrbState {
  if (mode === "error") return "error";
  if (mode === "complete") return "success";
  if (mode === "guiding") return "guiding";
  if (mode === "thinking" || busy) return "thinking";
  if (mode === "responding") return "guiding";
  return "idle";
}

export const SwifyCommandBar = forwardRef<HTMLDivElement, SwifyCommandBarProps>(
  function SwifyCommandBar(
    {
      mode,
      busy = false,
      tutorLine,
      guidance,
      errorMessage,
      onSubmitGoal,
      onDismiss,
      onRetry,
    },
    ref,
  ) {
    const inputRef = useRef<HTMLInputElement>(null);
    const visible = mode !== "closed";
    const interactive = mode === "input" || mode === "error" || mode === "complete";

    useEffect(() => {
      if (mode !== "input") return undefined;

      const focusInput = () => {
        inputRef.current?.focus({ preventScroll: true });
      };

      focusInput();
      const raf = window.requestAnimationFrame(() => {
        focusInput();
        window.setTimeout(focusInput, 0);
      });

      return () => window.cancelAnimationFrame(raf);
    }, [mode]);

    function handleSubmit(event: FormEvent) {
      event.preventDefault();
      const value = inputRef.current?.value ?? "";
      onSubmitGoal(value);
    }

    const orbState = orbStateForMode(mode, busy);

    return (
      <AnimatePresence>
        {visible && (
          <div className="swify-command-anchor">
            <motion.div
              ref={ref}
              className={`swify-command-bar swify-command-bar--${mode} ${
                interactive ? "swify-command-bar--interactive" : ""
              }`.trim()}
              role={mode === "input" ? "dialog" : "status"}
              aria-label="Swify"
              initial={{ opacity: 0, y: -4, scale: 0.99 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -3, scale: 0.99 }}
              transition={{ type: "spring", stiffness: 620, damping: 42, mass: 0.75 }}
            >
              <span className="swify-command-bar__accent" aria-hidden />
              <div className="swify-command-bar__core-well">
                <SwifyOrb state={orbState} size="md" />
              </div>
              <div className="swify-command-bar__main">
                {mode === "input" ? (
                  <form className="swify-command-bar__form" onSubmit={handleSubmit}>
                    <input
                      ref={inputRef}
                      className="swify-command-bar__input"
                      type="text"
                      name="goal"
                      autoComplete="off"
                      spellCheck={false}
                      placeholder={SWIFY_INPUT_PLACEHOLDER}
                      disabled={busy}
                      aria-label={SWIFY_INPUT_PLACEHOLDER}
                    />
                  </form>
                ) : (
                  <div className="swify-command-bar__content">
                    <div className="swify-command-bar__copy">
                      {mode === "thinking" && (
                        <p className="swify-command-bar__primary">Thinking…</p>
                      )}
                      {mode === "responding" && tutorLine && (
                        <p className="swify-command-bar__primary">{tutorLine}</p>
                      )}
                      {mode === "guiding" && guidance && (
                        <div className="swify-command-bar__guide-lines">
                          <p className="swify-command-bar__primary">
                            Step {guidance.stepNumber} of {guidance.stepTotal}
                          </p>
                          <p className="swify-command-bar__secondary">{guidance.instruction}</p>
                        </div>
                      )}
                      {mode === "error" && errorMessage && (
                        <>
                          <p className="swify-command-bar__primary">{errorMessage}</p>
                          {onRetry && (
                            <button
                              type="button"
                              className="swify-command-bar__retry"
                              onClick={onRetry}
                            >
                              Try again
                            </button>
                          )}
                        </>
                      )}
                      {mode === "complete" && (
                        <p className="swify-command-bar__primary">You're all set.</p>
                      )}
                    </div>
                    {(mode === "error" || mode === "complete") && (
                      <button
                        type="button"
                        className="swify-command-bar__dismiss"
                        onClick={onDismiss}
                        aria-label="Dismiss"
                      >
                        ×
                      </button>
                    )}
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    );
  },
);
