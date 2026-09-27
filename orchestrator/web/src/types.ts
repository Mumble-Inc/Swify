export type RunStatus =
  | "PENDING"
  | "PLANNING"
  | "RUNNING"
  | "INTEGRATING"
  | "INTEGRATION_CONFLICT"
  | "FIXING"
  | "FINAL_REVIEW"
  | "CHANGES_REQUIRED"
  | "FINAL_TEST"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export type RunPhase =
  | "MISSIONS"
  | "INTEGRATION"
  | "REVIEW"
  | "FINAL_VERIFICATION"
  | "COMPLETE";

export type MissionStatus =
  | "QUEUED"
  | "BLOCKED"
  | "READY"
  | "STARTING"
  | "RUNNING"
  | "VERIFYING"
  | "TESTING"
  | "REVIEWING"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export interface MissionEvent {
  timestamp: string;
  message: string;
  kind: string;
  data?: Record<string, unknown>;
}

export interface TestResult {
  command: string;
  exit_code: number;
  stdout: string;
  stderr: string;
  duration_seconds: number;
  passed: boolean;
  tests_run?: number | null;
  failures?: number | null;
  env_mismatch?: boolean;
}

export interface MissionVerificationResult {
  requirements_checked: string[];
  requirements_satisfied: boolean;
  missing_requirements: string[];
  implementation_issues: string[];
  tests_run?: number | null;
  tests_passed: boolean;
  tests_failed?: number | null;
  regression_findings: string[];
  final_verdict: "PASS" | "FAIL";
  summary?: string;
  attempt?: number;
}

export interface Mission {
  id: string;
  title: string;
  description: string;
  role: string;
  status: MissionStatus;
  branch: string;
  worktree_path: string;
  dependencies: string[];
  current_phase: string;
  progress: string;
  changed_files: { added: string[]; modified: string[]; deleted: string[] };
  test_status?: TestResult | null;
  verification_result?: MissionVerificationResult | null;
  verify_fix_attempts?: number;
  error?: string | null;
  final_summary?: string | null;
  events: MissionEvent[];
  start_time?: string | null;
  end_time?: string | null;
}

export interface ReviewIssue {
  severity: string;
  file: string;
  description: string;
}

export interface FinalReviewResult {
  status: string;
  issues: ReviewIssue[];
  summary: string;
  raw_log_path?: string | null;
}

export interface IntegrationState {
  branch: string;
  worktree_path: string;
  merged_missions: string[];
  conflict: boolean;
  conflicting_missions: string[];
  conflicting_files: string[];
  merge_output: string;
}

export interface ControlRun {
  run_id: string;
  goal: string;
  status: RunStatus;
  run_phase?: RunPhase;
  created_at: string;
  ended_at?: string | null;
  missions: Mission[];
  max_concurrent_agents: number;
  provider: string;
  model: string;
  integration_branch?: string | null;
  integration_worktree?: string | null;
  integration?: IntegrationState | null;
  final_review?: FinalReviewResult | null;
  final_verification?: TestResult | null;
  review_fix_cycles?: number;
  final_summary?: string | null;
  errors: string[];
}

export interface RunSummary {
  run_id: string;
  goal: string;
  status: RunStatus;
  created_at: string;
  mission_count: number;
  running: number;
  completed: number;
  failed: number;
}
