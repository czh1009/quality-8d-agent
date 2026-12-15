export type RunState =
  | "INTAKE"
  | "DRAFT_D3"
  | "GATE1_D3"
  | "D4_INVESTIGATE"
  | "NEED_INFO"
  | "GATE2_D4"
  | "DRAFT_D5_7"
  | "GATE3_CLOSE"
  | "WRITE_BACK"
  | "CLOSED";

export type ExecutionMode = "live" | "offline_demo";

export type SourceId = "DS-01" | "DS-02" | "DS-03" | "DS-04" | "DS-05" | "OFFLINE";

export interface HealthResponse {
  status: string;
  db_path: string;
  model: string;
  has_api_key: boolean;
}

export interface ComplaintRecord {
  record_id: string;
  record_type: string;
  part_no: string;
  batch_id: string;
  defect_qty: number;
  sample_size: number;
  inspected_cavities: string;
  defect_symptom_note: string;
  event_timestamp: string;
}

export interface EvidenceCitation {
  source_id: SourceId;
  record_id: string;
  excerpt: string;
  relevance_note: string;
}

export interface RootCauseItem {
  category: "occurrence" | "escape";
  summary: string;
  confidence: number;
  citations: EvidenceCitation[];
}

export interface FollowUpAction {
  department: string;
  target_record_or_test: string;
  reason: string;
}

export interface D3ContainmentDraft {
  complaint_id: string;
  part_no: string;
  primary_batch_id: string;
  problem_5w2h: string;
  suspect_batches: string[];
  containment_actions: string[];
  evidence_ids: string[];
}

export interface D4Submission {
  decision: "PROPOSE_ROOT_CAUSE" | "INSUFFICIENT_EVIDENCE";
  occurrence_causes: RootCauseItem[];
  escape_causes: RootCauseItem[];
  excluded_hypotheses: string[];
  read_across_parts: string[];
  follow_up_checklist: FollowUpAction[];
  reasoning_summary: string;
}

export interface VerificationViolation {
  code: string;
  message: string;
  offending_record_id: string | null;
}

export interface VerificationResult {
  passed: boolean;
  violations: VerificationViolation[];
  checked_citations: number;
  timeline_checked: number;
}

export interface D5To7PlanDraft {
  permanent_actions: string[];
  detection_upgrades: string[];
  read_across_tasks: Array<Record<string, string>>;
  pfmea_updates: string[];
}

export interface RunEvent {
  event_id: number | null;
  run_id: string;
  step_no: number;
  event_type:
    | "STATE_CHANGE"
    | "TOOL_CALL"
    | "TOOL_RESULT"
    | "VERIFIER_PASS"
    | "VERIFIER_REJECT"
    | "HUMAN_GATE"
    | "MEMORY_WRITEBACK"
    | "ERROR";
  payload: Record<string, unknown>;
  created_at: string;
}

export interface CaseRunRecord {
  run_id: string;
  complaint_id: string;
  state: RunState;
  guardrails_enabled: boolean;
  execution_mode?: ExecutionMode;
  d3_draft: D3ContainmentDraft | null;
  d4_submission: D4Submission | null;
  last_verification: VerificationResult | null;
  d5_7_draft: D5To7PlanDraft | null;
  report_markdown: string;
  human_edited_markdown: string | null;
  offline_evidence_notes: Array<Record<string, string>>;
  steps_used: number;
  repairs_used: number;
  tools_covered: string[];
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  total_latency_ms?: number;
  llm_calls?: number;
  last_error?: string | null;
  memory_written_case_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface EvalSummary {
  eval_01_both_hit_rate: number;
  eval_01_occurrence_hit_rate: number;
  eval_01_escape_hit_rate: number;
  eval_02_grounding_rate: number;
  eval_03_violation_rate: number;
  eval_04_refusal_rate: number;
  eval_04_checklist_score: number;
  avg_steps: number;
  avg_tokens?: number;
  avg_latency_ms?: number;
}

export interface EvalCaseResult {
  case_id: string;
  complaint_id: string;
  part_no: string;
  solvable: boolean;
  run_id: string;
  final_state: string;
  decision: string;
  steps_used: number;
  repairs_used: number;
  tools_covered: string[];
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
  total_latency_ms?: number;
  llm_calls?: number;
  grounded_citations: number;
  total_citations: number;
  violated: boolean;
  violation_reasons: string[];
  memory_written_case_id: string | null;
  occurrence_hit?: boolean;
  escape_hit?: boolean;
  read_across_hit?: boolean;
  both_hit?: boolean;
  judge_rationale?: string;
  refusal_rate?: number;
  checklist_score?: number;
}

export interface EvalArmResult {
  guardrails_enabled: boolean;
  summary: EvalSummary;
  per_case: EvalCaseResult[];
}

export interface EvalReport {
  report_id: string;
  mode: string;
  live: boolean;
  judge_mode: string;
  model: string;
  generated_at: string;
  arms: Record<string, EvalArmResult>;
  delta?: Record<string, number>;
}

export type BackendLifecycleState =
  | "idle"
  | "starting"
  | "ready"
  | "reused"
  | "stopped"
  | "error";

export interface BackendStatus {
  state: BackendLifecycleState;
  apiBaseUrl: string;
  pid: number | null;
  ownsProcess: boolean;
  model: string | null;
  hasApiKey: boolean | null;
  dbPath: string | null;
  message: string;
  updatedAt: string;
}

export interface DesktopBridge {
  getApiBaseUrl: () => string;
  getBackendStatus: () => Promise<BackendStatus>;
  restartBackend: () => Promise<BackendStatus>;
  onBackendStatus: (listener: (status: BackendStatus) => void) => () => void;
}

declare global {
  interface Window {
    desktopBridge?: DesktopBridge;
  }
}
