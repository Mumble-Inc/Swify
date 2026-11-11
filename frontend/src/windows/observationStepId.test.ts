import assert from "node:assert/strict";
import { test } from "node:test";

import { observationStepIdForRequest } from "./observationStepId.ts";

test("observation_request step_id overrides stale displayed step", () => {
  const request = {
    need_snapshot: true,
    need_frame: false,
    step_id: "navigate-to-google",
  };
  assert.equal(
    observationStepIdForRequest(request, "focus-address-bar"),
    "navigate-to-google",
  );
});

test("snapshot without request step_id falls back to displayed step", () => {
  assert.equal(observationStepIdForRequest(undefined, "focus-address-bar"), "focus-address-bar");
  assert.equal(observationStepIdForRequest({}, "focus-address-bar"), "focus-address-bar");
});

test("regression: old client would tag focus-address-bar after step 1 advance", () => {
  const displayedAfterStepCompleted = "focus-address-bar";
  const backendRequest = {
    step_id: "navigate-to-google",
    need_snapshot: true,
  };
  const wrong = displayedAfterStepCompleted;
  const correct = observationStepIdForRequest(backendRequest, displayedAfterStepCompleted);
  assert.notEqual(correct, wrong);
  assert.equal(correct, "navigate-to-google");
});
