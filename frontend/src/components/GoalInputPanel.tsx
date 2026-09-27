import { FormEvent, useEffect, useRef } from "react";
import "./GoalInputPanel.css";

type GoalInputPanelProps = {
  open: boolean;
  busy: boolean;
  onSubmitGoal: (text: string) => void;
  onCancel: () => void;
};

/**
 * Text goal entry today; speech-to-text should call the same onSubmitGoal callback later.
 */
export function GoalInputPanel({ open, busy, onSubmitGoal, onCancel }: GoalInputPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      inputRef.current?.focus();
    }
  }, [open]);

  if (!open) return null;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const value = inputRef.current?.value ?? "";
    onSubmitGoal(value);
  }

  return (
    <div className="goal-input-backdrop" role="dialog" aria-label="Tell Swify your goal">
      <form className="goal-input-panel" onSubmit={handleSubmit}>
        <label className="goal-input-label" htmlFor="swify-goal">
          What would you like to do?
        </label>
        <input
          id="swify-goal"
          ref={inputRef}
          className="goal-input-field"
          type="text"
          autoComplete="off"
          placeholder='e.g. "help me search for puppy images"'
          disabled={busy}
        />
        <p className="goal-input-hint">Press Enter to start · Esc to cancel</p>
        <button type="button" className="goal-input-cancel" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </form>
    </div>
  );
}
