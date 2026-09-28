/** Task+step identity for verification / advance (Lume-style step lifecycle). */

export function completionKey(taskId: string, stepId: string): string {
  return `${taskId}:${stepId}`;
}

export function verificationWaiterKey(taskId: string, stepId: string): string {
  return completionKey(taskId, stepId);
}

export type StepLifecycleState = {
  activeCompletionKey: string | null;
  committedCompletionKeys: Set<string>;
  verificationInFlightKey: string | null;
  advanceInFlightKey: string | null;
  guideFrameRef: string | null;
  guideTaskId: string | null;
  guideStepId: string | null;
};

export function createStepLifecycleState(): StepLifecycleState {
  return {
    activeCompletionKey: null,
    committedCompletionKeys: new Set(),
    verificationInFlightKey: null,
    advanceInFlightKey: null,
    guideFrameRef: null,
    guideTaskId: null,
    guideStepId: null,
  };
}

export function isCompletionCommitted(
  state: StepLifecycleState,
  taskId: string,
  stepId: string,
): boolean {
  return state.committedCompletionKeys.has(completionKey(taskId, stepId));
}

export function commitCompletion(
  state: StepLifecycleState,
  taskId: string,
  stepId: string,
): void {
  state.committedCompletionKeys.add(completionKey(taskId, stepId));
}

export function canStartVerification(
  state: StepLifecycleState,
  taskId: string,
  stepId: string,
): boolean {
  const key = completionKey(taskId, stepId);
  if (state.committedCompletionKeys.has(key)) return false;
  if (state.verificationInFlightKey === key) return false;
  if (state.advanceInFlightKey === key) return false;
  return true;
}
