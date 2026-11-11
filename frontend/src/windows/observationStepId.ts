import type { ObservationRequest } from "../api/types";

/** Step id stamped on a snapshot answering an `observation_request`. */
export function observationStepIdForRequest(
  request: ObservationRequest | undefined,
  displayedStepId: string | null,
): string | null {
  return request?.step_id ?? displayedStepId;
}
