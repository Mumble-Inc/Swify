import { useLayoutEffect, useRef, useState } from "react";

import { TargetBounds } from "../api/types";
import {
  placeInstructionNearTarget,
  type InstructionPlacement,
} from "../lib/coordinates";
import { SwifyOrb } from "./swify/SwifyOrb";
import { isSwifyDebugUi } from "../lib/swifyDebug";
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
};

export function GuideOverlay({
  instruction,
  target,
  visible,
  stepId,
  viewportWidth,
  viewportHeight,
  showDebug = false,
  debugInfo,
}: GuideOverlayProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const [cardSize, setCardSize] = useState({ width: 220, height: 36 });
  const [placement, setPlacement] = useState<InstructionPlacement | null>(null);
  const debugOn = showDebug && isSwifyDebugUi();

  useLayoutEffect(() => {
    const el = cardRef.current;
    if (!visible || !el) return undefined;

    const measure = () => {
      const width = el.offsetWidth || 220;
      const height = el.offsetHeight || 36;
      setCardSize({ width, height });
    };

    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [visible, instruction, stepId]);

  useLayoutEffect(() => {
    if (!visible) return;
    setPlacement(
      placeInstructionNearTarget(
        target,
        { width: viewportWidth, height: viewportHeight },
        cardSize,
      ),
    );
  }, [visible, target, viewportWidth, viewportHeight, cardSize, instruction, stepId]);

  if (!visible) {
    return null;
  }

  const hasTarget = target && target.width > 0 && target.height > 0;
  const statusOnly = Boolean(instruction && !hasTarget);
  const centerX = hasTarget ? target.x + target.width / 2 : 0;
  const centerY = hasTarget ? target.y + target.height / 2 : 0;

  const instructionStyle = placement
    ? {
        top: placement.top,
        left: placement.left,
        right: placement.right,
        bottom: "auto",
        maxWidth: placement.maxWidth,
        transform: placement.transform,
      }
    : undefined;

  return (
    <div className="guide-overlay" aria-live="polite">
      {hasTarget && (
        <>
          <div
            className="guide-spotlight"
            style={{
              // CSS mask positions use % of element box; spotlight layer is full viewport.
              ["--spot-x" as string]: `${centerX}px`,
              ["--spot-y" as string]: `${centerY}px`,
              ["--spot-w" as string]: `${target.width + 48}px`,
              ["--spot-h" as string]: `${target.height + 48}px`,
            }}
          />
          <div
            className="guide-highlight"
            style={{
              left: target.x,
              top: target.y,
              width: target.width,
              height: target.height,
            }}
          >
            <span className="guide-highlight__ring" aria-hidden />
          </div>
        </>
      )}

      {debugOn && target && debugInfo && (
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

      {instruction && (
        <div
          ref={cardRef}
          className={`guide-instruction${statusOnly ? " guide-instruction--status" : ""}`}
          data-placement={placement?.placement ?? "top-band"}
          style={instructionStyle}
        >
          <SwifyOrb state="guiding" size="sm" />
          <p className="guide-instruction-text">{instruction}</p>
        </div>
      )}
    </div>
  );
}
