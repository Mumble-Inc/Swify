import assert from "node:assert/strict";
import { test } from "node:test";

import {
  canStartVerification,
  commitCompletion,
  completionKey,
  createStepLifecycleState,
  isCompletionCommitted,
} from "./stepLifecycle.ts";

test("completion key is task and step scoped", () => {
  assert.equal(completionKey("t1", "s1"), "t1:s1");
});

test("committed step cannot verify again", () => {
  const lc = createStepLifecycleState();
  commitCompletion(lc, "task-1", "nav-open-address");
  assert.equal(isCompletionCommitted(lc, "task-1", "nav-open-address"), true);
  assert.equal(canStartVerification(lc, "task-1", "nav-open-address"), false);
});

test("verification in flight blocks duplicate start", () => {
  const lc = createStepLifecycleState();
  lc.verificationInFlightKey = completionKey("task-1", "nav-open-address");
  assert.equal(canStartVerification(lc, "task-1", "nav-open-address"), false);
  assert.equal(canStartVerification(lc, "task-1", "nav-enter-google"), true);
});
