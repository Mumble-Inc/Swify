import { TargetBounds } from "../api/types";
import "./GuideOverlay.css";

type GuideOverlayProps = {
  instruction: string | null;
  /** CSS pixels, after physical-to-CSS conversion. */
  target: TargetBounds | null;
  visible: boolean;
  stepId?: string | null;
  action?: string | null;
};

export function GuideOverlay({
  instruction,
  target,
  visible,
  stepId,
  action,
}: GuideOverlayProps) {
  if (!visible) {
    return null;
  }

  return (
    <div className="guide-overlay" aria-live="polite">
      {target && (
        <div
          className="guide-highlight"
          style={{
            left: target.x,
            top: target.y,
            width: target.width,
            height: target.height,
          }}
        />
      )}
      <div className="guide-instruction">
        {instruction && <p className="guide-instruction-text">{instruction}</p>}
        {(stepId || action) && (
          <p className="guide-meta">
            {stepId && <span>Step: {stepId}</span>}
            {action && <span> · Action: {action}</span>}
          </p>
        )}
        <p className="guide-hint">Press Space when you’ve completed this step</p>
      </div>
    </div>
  );
}
