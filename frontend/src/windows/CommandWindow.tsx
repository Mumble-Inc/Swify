import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { SwifyMark, type MarkState } from "../components/SwifyMark";
import {
  hideCommandBar,
  isDesktop,
  openPrivacySettings,
  permissionReport,
  requestAccessibility,
  requestScreenRecording,
  type PermissionReport,
  type PermissionState,
} from "../platform/tauri";
import {
  onStatus,
  requestCancel,
  submitGoal,
  type CommandStatus,
} from "../lib/windowBus";
import "./CommandWindow.css";

/**
 * The command bar.
 *
 * Presentation only: it collects a goal, shows status, and offers permission
 * recovery. The overlay window owns the session and decides everything else.
 */

const PLACEHOLDER = "Ask Swify to show you how…";
const PRINCIPLE = "Swify points. You do the clicking.";

const EXAMPLES = [
  "Use Google to find information",
  "Go to wikipedia.org",
  "Search for beginner Swift tutorials",
];

function markFor(state: CommandStatus["state"]): MarkState {
  if (state === "working") return "thinking";
  if (state === "guiding") return "guiding";
  if (state === "completed") return "verified";
  if (state === "error") return "problem";
  return "idle";
}

function permissionCopy(state: PermissionState, name: string): string | null {
  if (state === "granted" || state === "unsupported") return null;
  if (state === "not_requested") {
    return `${name} hasn't been granted yet.`;
  }
  return `${name} is off for Swify.`;
}

export function CommandWindow() {
  const [value, setValue] = useState("");
  const [status, setStatus] = useState<CommandStatus>({ state: "idle", message: "" });
  const [permissions, setPermissions] = useState<PermissionReport | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => onStatus(setStatus), []);

  useEffect(() => {
    const refresh = () => {
      void permissionReport().then(setPermissions);
    };
    refresh();
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, []);

  useEffect(() => {
    const focus = () => inputRef.current?.focus();
    focus();
    window.addEventListener("focus", focus);
    document.addEventListener("visibilitychange", focus);
    return () => {
      window.removeEventListener("focus", focus);
      document.removeEventListener("visibilitychange", focus);
    };
  }, []);

  const dismiss = () => {
    setValue("");
    if (isDesktop()) void hideCommandBar();
  };

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        if (status.canStop) {
          void requestCancel();
        }
        dismiss();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [status.canStop]);

  const send = (goal: string) => {
    const trimmed = goal.trim();
    if (!trimmed || status.state === "working") return;
    setValue("");
    void submitGoal(trimmed);
  };

  const busy = status.state === "working";
  const showExamples = status.state === "idle" && value.trim().length === 0 && !status.message;

  const axIssue = permissionCopy(permissions?.accessibility ?? "granted", "Accessibility");
  const screenIssue = permissionCopy(
    permissions?.screen_recording ?? "granted",
    "Screen Recording",
  );

  return (
    <motion.div
      className="command glass-elevated--product neumorphic-raised--product surface-product-inset-highlight"
      initial={{ opacity: 0, y: -12, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 480, damping: 32, mass: 0.55 }}
    >
      <div className="command__layout">
        <div className="command__jewel" aria-hidden>
          <div className="glass-icon--product">
            <SwifyMark state={markFor(status.state)} size={28} />
          </div>
        </div>

        <div className="command__main">
          <div className="command__row">
            <input
              ref={inputRef}
              className="command__input"
              type="text"
              value={value}
              placeholder={PLACEHOLDER}
              spellCheck={false}
              autoComplete="off"
              aria-label="What would you like to learn?"
              disabled={busy}
              onChange={(event) => setValue(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  send(value);
                }
              }}
            />

            {status.stepTotal && status.stepTotal > 1 ? (
              <span className="command__progress">
                {status.stepNumber}
                <span>/</span>
                {status.stepTotal}
              </span>
            ) : status.canStop ? (
              <button
                type="button"
                className="command__stop"
                onClick={() => void requestCancel()}
              >
                Stop
              </button>
            ) : (
              <kbd className="command__key" aria-hidden>
                ⏎
              </kbd>
            )}
          </div>

          <div className="command__footer">
            <AnimatePresence mode="wait" initial={false}>
              {status.message ? (
                <motion.p
                  key={status.message}
                  className="command__status"
                  data-state={status.state}
                  initial={{ opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.16, ease: [0.16, 1, 0.3, 1] }}
                >
                  {status.message}
                </motion.p>
              ) : showExamples ? (
                <motion.div
                  key="examples"
                  className="command__examples"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                >
                  {EXAMPLES.map((example) => (
                    <button
                      key={example}
                      type="button"
                      className="command__example"
                      onClick={() => send(example)}
                    >
                      {example}
                    </button>
                  ))}
                </motion.div>
              ) : (
                <motion.p
                  key="principle"
                  className="command__principle"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                >
                  {PRINCIPLE}
                </motion.p>
              )}
            </AnimatePresence>
          </div>

          {(axIssue || screenIssue) && (
            <div className="command__permissions" role="status">
              {axIssue && (
                <p>
                  {axIssue}{" "}
                  <button
                    type="button"
                    onClick={() => {
                      void requestAccessibility().then(() =>
                        permissionReport().then(setPermissions),
                      );
                      void openPrivacySettings("accessibility");
                    }}
                  >
                    Open Settings
                  </button>
                </p>
              )}
              {screenIssue && (
                <p>
                  {screenIssue}{" "}
                  <button
                    type="button"
                    onClick={() => {
                      void requestScreenRecording().then(() =>
                        permissionReport().then(setPermissions),
                      );
                      void openPrivacySettings("screen_recording");
                    }}
                  >
                    Open Settings
                  </button>
                </p>
              )}
            </div>
          )}
        </div>
      </div>
    </motion.div>
  );
}
