import { useLayoutEffect, useRef, useState } from "react";

import { TargetBounds } from "../api/types";
import {
  placeInstructionNearTarget,
  type InstructionPlacement,
} from "../lib/coordinates";
import "./GuideOverlay.css";

export type GuideOverlayDebugInfo = {
  backendTarget: TargetBounds | null;
  cssTarget: TargetBounds | null;
  captureWidth: number;
  captureHeight: number;
  scaleFactor: number;
  source: string | null;
};

type GuideOverlayProps = {
  instruction: string | null;
  /** CSS pixels within the overlay window. */
  target: TargetBounds | null;
  visible: boolean;
  stepId?: string | null;
  action?: string | null;
  viewportWidth: number;
  viewportHeight: number;
  showDebug?: boolean;
  debugInfo?: GuideOverlayDebugInfo | null;
  /** Space completes step (MVP test shortcut), not proof of clicking the target. */
  completionHint?: string;
};

export function GuideOverlay({
  instruction,
  target,
  visible,
  stepId,
  action,
  viewportWidth,
  viewportHeight,
  showDebug = false,
  debugInfo,
  completionHint = "Press Space when you’ve completed this step (MVP shortcut — not click verification).",
}: GuideOverlayProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [placement, setPlacement] = useState<InstructionPlacement | null>(null);

  useLayoutEffect(() => {
    if (!visible) return;
    const height = cardRef.current?.offsetHeight ?? 132;
    setPlacement(
      placeInstructionNearTarget(target, {
        width: viewportWidth,
        height: viewportHeight,
      }, height),
    );
  }, [visible, target, viewportWidth, viewportHeight, instruction, stepId]);

  if (!visible) {
    return null;
  }

  const instructionStyle = placement
    ? {
        top: placement.top,
        left: placement.left,
        right: placement.right,
        bottom: "auto",
        maxWidth: placement.maxWidth,
      }
    : undefined;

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

      {showDebug && target && debugInfo && (
        <div
          className="guide-debug-label"
          style={{
            left: target.x,
            top: Math.max(8, target.y - 8),
          }}
        >
          <div>TARGET: x={Math.round(target.x)} y={Math.round(target.y)}</div>
          <div>
            w={Math.round(target.width)} h={Math.round(target.height)}
          </div>
          <div>
            SCREEN: {debugInfo.captureWidth}×{debugInfo.captureHeight} scale=
            {debugInfo.scaleFactor}
          </div>
          <div>SOURCE: {debugInfo.source ?? "unknown"}</div>
        </div>
      )}

      <div
        ref={cardRef}
        className="guide-instruction"
        data-placement={placement?.placement ?? "top-band"}
        style={instructionStyle}
      >
        {instruction && <p className="guide-instruction-text">{instruction}</p>}
        {(stepId || action) && (
          <p className="guide-meta">
            {stepId && <span>Step: {stepId}</span>}
            {action && <span> · Action: {action}</span>}
          </p>
        )}
        <p className="guide-hint">{completionHint}</p>
      </div>
    </div>
  );
}
