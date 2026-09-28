import assert from "node:assert/strict";
import { test } from "node:test";

/** Mirrors App.tsx advance de-duplication key. */
function shouldSkipAdvance(
  advancingKey: string | null,
  taskId: string,
  stepId: string,
): boolean {
  return advancingKey === `${taskId}:${stepId}`;
}

test("exactly one advance per task+step key", () => {
  let advancing: string | null = null;
  const taskId = "task-1";
  const stepId = "nav-open-address";
  const key = `${taskId}:${stepId}`;

  assert.equal(shouldSkipAdvance(advancing, taskId, stepId), false);
  advancing = key;
  assert.equal(shouldSkipAdvance(advancing, taskId, stepId), true);
  advancing = null;
  assert.equal(shouldSkipAdvance(advancing, taskId, stepId), false);
});
