import assert from "node:assert/strict";
import { test } from "node:test";

import {
  VERIFICATION_ACTIVE_TIMEOUT_MS,
  VERIFICATION_ACK_TIMEOUT_MS,
  applyVerificationWaitEvent,
  deadlineForVerificationWait,
  initialVerificationWaitDiagnostics,
  verificationWaitTimedOut,
} from "./verificationWait.ts";

test("ack phase uses shorter budget until verification_started", () => {
  const t0 = 1_000;
  const diag = initialVerificationWaitDiagnostics("nav-open-address", t0);
  assert.equal(diag.phase, "awaiting_ack");
  assert.equal(deadlineForVerificationWait(diag), t0 + VERIFICATION_ACK_TIMEOUT_MS);

  const afterAck = applyVerificationWaitEvent(diag, {
    type: "verification_started",
    stepId: "nav-open-address",
    atMs: t0 + 500,
  });
  assert.equal(afterAck.phase, "awaiting_result");
  assert.equal(afterAck.ackAtMs, t0 + 500);
  assert.equal(
    deadlineForVerificationWait(afterAck),
    t0 + 500 + VERIFICATION_ACTIVE_TIMEOUT_MS,
  );
});

test("slow verification (>15s) remains in awaiting_result until result", () => {
  const t0 = 0;
  let diag = initialVerificationWaitDiagnostics("step-1", t0);
  diag = applyVerificationWaitEvent(diag, {
    type: "verification_started",
    stepId: "step-1",
    atMs: 100,
  });

  const at16s = 16_000;
  assert.equal(diag.phase, "awaiting_result");
  assert.ok(at16s < deadlineForVerificationWait(diag));

  diag = applyVerificationWaitEvent(diag, {
    type: "verification_result",
    stepId: "step-1",
    atMs: 72_000,
    result: { step_id: "step-1", status: "passed", message: "ok", details: {} },
  });
  assert.equal(diag.phase, "settled");
  assert.equal(diag.settledAtMs, 72_000);
});

test("timeout message distinguishes ack vs active phase", () => {
  const ackTimeout = verificationWaitTimedOut(
    initialVerificationWaitDiagnostics("s", 0),
    50_000,
  );
  assert.match(ackTimeout.error ?? "", /verification_started/);

  let active = initialVerificationWaitDiagnostics("s", 0);
  active = applyVerificationWaitEvent(active, {
    type: "verification_started",
    stepId: "s",
    atMs: 1,
  });
  const activeTimeout = verificationWaitTimedOut(active, 200_000);
  assert.match(activeTimeout.error ?? "", /verification_result/);
});
