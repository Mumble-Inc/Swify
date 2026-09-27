import { useEffect, useState } from "react";

import { API_BASE } from "../api/types";
import {
  getGuideDiagnostics,
  patchGuideDiagnostics,
  subscribeGuideDiagnostics,
  type GuideDiagnostics,
} from "../lib/guideDiagnostics";
import "./GuideDebugPanel.css";

type GuideDebugPanelProps = {
  taskId: string | null;
};

export function GuideDebugPanel({ taskId }: GuideDebugPanelProps) {
  const [diag, setDiag] = useState<GuideDiagnostics>(() => getGuideDiagnostics());
  const [open, setOpen] = useState(true);

  useEffect(() => {
    return subscribeGuideDiagnostics(() => setDiag(getGuideDiagnostics()));
  }, []);

  useEffect(() => {
    if (!import.meta.env.DEV || !taskId) return;
    let cancelled = false;
    const poll = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/v1/tasks/${taskId}/diagnostics`);
        if (!res.ok) return;
        const body = (await res.json()) as Record<string, unknown>;
        if (!cancelled) {
          patchGuideDiagnostics({
            understandingSource:
              typeof body.understanding_source === "string"
                ? body.understanding_source
                : null,
            backendDiagnostics: body,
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

  if (!import.meta.env.DEV) {
    return null;
  }

  const preview = diag.lastCapturePreviewBase64;
  const backendTarget = diag.backendTarget;
  const cssTarget = diag.overlayCssTarget;

  return (
    <div className={`guide-debug-panel ${open ? "open" : "collapsed"}`}>
      <button
        type="button"
        className="guide-debug-toggle"
        onClick={() => setOpen((value) => !value)}
      >
        Swify diagnostics {open ? "▾" : "▸"}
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
          {preview && (
            <div className="guide-debug-preview">
              <h4>Latest capture (with targets)</h4>
              <div className="guide-debug-preview-frame">
                <img
                  alt="Latest screen capture"
                  src={`data:image/png;base64,${preview}`}
                />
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
                Orange = backend target (capture px). Cyan = overlay CSS mapped back to preview.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
