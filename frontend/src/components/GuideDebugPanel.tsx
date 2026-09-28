import { forwardRef, useEffect, useState } from "react";

import { API_BASE } from "../api/types";
import type { MonitorCapture } from "../lib/capture";
import {
  getGuideDiagnostics,
  patchGuideDiagnostics,
  subscribeGuideDiagnostics,
  type GuideDiagnostics,
} from "../lib/guideDiagnostics";
import { isSwifyDebugUi, toggleSwifyDebugUi } from "../lib/swifyDebug";
import "./GuideDebugPanel.css";

type GuideDebugPanelProps = {
  taskId: string | null;
  capturePreview?: MonitorCapture | null;
};

export const GuideDebugPanel = forwardRef<HTMLDivElement, GuideDebugPanelProps>(
  function GuideDebugPanel({ taskId, capturePreview }, ref) {
  const [diag, setDiag] = useState<GuideDiagnostics>(() => getGuideDiagnostics());
  const [open, setOpen] = useState(true);

  useEffect(() => {
    return subscribeGuideDiagnostics(() => setDiag(getGuideDiagnostics()));
  }, []);

  useEffect(() => {
    if (!isSwifyDebugUi() || !taskId) return;
    let cancelled = false;
    const poll = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/v1/tasks/${taskId}/diagnostics`);
        if (!res.ok) return;
        const body = (await res.json()) as Record<string, unknown>;
        if (!cancelled) {
          const pipeline =
            body.pipeline && typeof body.pipeline === "object"
              ? (body.pipeline as Record<string, unknown>)
              : body;
          patchGuideDiagnostics({
            understandingSource:
              typeof pipeline.source === "string"
                ? pipeline.source
                : typeof body.understanding_source === "string"
                  ? body.understanding_source
                  : null,
            backendDiagnostics: body,
            detectedElements: Array.isArray(pipeline.detected_elements)
              ? (pipeline.detected_elements as Array<Record<string, unknown>>)
              : [],
            groundingCandidates: Array.isArray(pipeline.grounding_candidates)
              ? (pipeline.grounding_candidates as Array<Record<string, unknown>>)
              : [],
          });
        }
      } catch {
        // SWIFY_DEBUG may be off
      }
    };
    void poll();
    const id = window.setInterval(() => void poll(), 2500);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [taskId]);

  if (!isSwifyDebugUi()) {
    return null;
  }

  const preview = diag.lastCapturePreviewBase64;
  const backendTarget = diag.backendTarget;
  const cssTarget = diag.overlayCssTarget;

  return (
    <div ref={ref} className={`guide-debug-panel ${open ? "open" : "collapsed"}`}>
      <button
        type="button"
        className="guide-debug-toggle"
        onClick={() => setOpen((value) => !value)}
      >
        Swify diagnostics {open ? "▾" : "▸"} · ⌘⇧D hide
      </button>
      <button
        type="button"
        className="guide-debug-close"
        onClick={() => {
          toggleSwifyDebugUi();
          window.dispatchEvent(new CustomEvent("swify-debug-toggle"));
        }}
      >
        Close debug
      </button>
      {open && (
        <div className="guide-debug-body">
          <div className="guide-debug-column">
            <h4>Capture + targets</h4>
            <pre>{JSON.stringify(
              {
                taskId: diag.taskId,
                stepId: diag.stepId,
                screen: diag.screen,
                source: diag.understandingSource,
                vlm_trace: diag.backendDiagnostics?.vlm_trace,
                vlm_attempts: diag.backendDiagnostics?.vlm_attempts,
                layer_attempts: diag.backendDiagnostics?.layer_attempts,
                grounding_reason: diag.backendDiagnostics?.grounding_reason,
                backendTarget,
                overlayCssTarget: cssTarget,
                layout: diag.layout,
              },
              null,
              2,
            )}</pre>
            <h4>Step lifecycle</h4>
            <pre>{diag.stepLifecycle.join("\n") || "(none)"}</pre>
            {diag.lastError && (
              <>
                <h4>Last error</h4>
                <pre>{diag.lastError}</pre>
              </>
            )}
          </div>
          {(preview || capturePreview) && (
            <div className="guide-debug-preview">
              <h4>Latest capture (with targets)</h4>
              <div className="guide-debug-preview-frame">
                <img
                  alt="Latest screen capture"
                  src={`data:image/png;base64,${preview ?? capturePreview?.png_base64 ?? ""}`}
                />
                {diag.screen &&
                  diag.detectedElements.map((el, index) => {
                    const b = el.bounds as Record<string, number> | undefined;
                    if (!b) return null;
                    return (
                      <div
                        key={`det-${index}`}
                        className="guide-debug-detected-rect"
                        style={{
                          left: `${(b.x / diag.screen!.display_width!) * 100}%`,
                          top: `${(b.y / diag.screen!.display_height!) * 100}%`,
                          width: `${(b.width / diag.screen!.display_width!) * 100}%`,
                          height: `${(b.height / diag.screen!.display_height!) * 100}%`,
                        }}
                      />
                    );
                  })}
                {diag.screen &&
                  diag.groundingCandidates.map((el, index) => {
                    const b = el.bounds as Record<string, number> | undefined;
                    if (!b) return null;
                    return (
                      <div
                        key={`cand-${index}`}
                        className="guide-debug-candidate-rect"
                        style={{
                          left: `${(b.x / diag.screen!.display_width!) * 100}%`,
                          top: `${(b.y / diag.screen!.display_height!) * 100}%`,
                          width: `${(b.width / diag.screen!.display_width!) * 100}%`,
                          height: `${(b.height / diag.screen!.display_height!) * 100}%`,
                        }}
                      />
                    );
                  })}
                {backendTarget && diag.screen && (
                  <div
                    className="guide-debug-backend-rect"
                    style={{
                      left: `${(backendTarget.x / diag.screen.display_width!) * 100}%`,
                      top: `${(backendTarget.y / diag.screen.display_height!) * 100}%`,
                      width: `${(backendTarget.width / diag.screen.display_width!) * 100}%`,
                      height: `${(backendTarget.height / diag.screen.display_height!) * 100}%`,
                    }}
                  />
                )}
                {cssTarget && diag.screen && (
                  <div
                    className="guide-debug-overlay-rect"
                    style={{
                      left: `${(cssTarget.x * (diag.screen.scale_factor ?? 1) / diag.screen.display_width!) * 100}%`,
                      top: `${(cssTarget.y * (diag.screen.scale_factor ?? 1) / diag.screen.display_height!) * 100}%`,
                      width: `${(cssTarget.width * (diag.screen.scale_factor ?? 1) / diag.screen.display_width!) * 100}%`,
                      height: `${(cssTarget.height * (diag.screen.scale_factor ?? 1) / diag.screen.display_height!) * 100}%`,
                    }}
                  />
                )}
              </div>
              <p className="guide-debug-legend">
                Green = detected elements. Purple = grounding candidates. Orange = final
                backend target. Cyan = overlay CSS mapped to preview.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
},
);
