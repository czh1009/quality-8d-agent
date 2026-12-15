import type {
  CaseRunRecord,
  ComplaintRecord,
  EvalReport,
  ExecutionMode,
  HealthResponse,
  RunEvent,
  SourceId,
} from "@/types/api";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export const RUN_EVENT_TYPES: ReadonlyArray<RunEvent["event_type"]> = [
  "STATE_CHANGE",
  "TOOL_CALL",
  "TOOL_RESULT",
  "VERIFIER_PASS",
  "VERIFIER_REJECT",
  "HUMAN_GATE",
  "MEMORY_WRITEBACK",
  "ERROR",
];

export function getApiBaseUrl(): string {
  if (typeof process !== "undefined" && process.env?.Q8D_API_BASE_URL) {
    return process.env.Q8D_API_BASE_URL.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined" && window.desktopBridge) {
    return window.desktopBridge.getApiBaseUrl().replace(/\/+$/, "");
  }
  return DEFAULT_API_BASE_URL;
}

export function inferSourceIdFromRecordId(recordId: string): SourceId | null {
  const id = recordId.trim().toUpperCase();
  if (id.startsWith("CMP-") || id.startsWith("IPQC-") || id.startsWith("OQC-")) {
    return "DS-01";
  }
  if (id.startsWith("WO-") || id.startsWith("ECN-")) {
    return "DS-02";
  }
  if (id.startsWith("MNT-")) {
    return "DS-03";
  }
  if (id.startsWith("IQC-")) {
    return "DS-04";
  }
  if (id.startsWith("8D-")) {
    return "DS-05";
  }
  if (id.startsWith("OFFLINE-")) {
    return "OFFLINE";
  }
  return null;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload?.detail) detail = payload.detail;
    } catch {
      // Keep HTTP status fallback
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health");
}

export async function fetchComplaints(): Promise<ComplaintRecord[]> {
  const res = await apiFetch<{ complaints: ComplaintRecord[] }>("/api/complaints");
  return res.complaints;
}

export async function fetchRuns(limit = 50): Promise<CaseRunRecord[]> {
  const res = await apiFetch<{ runs: CaseRunRecord[] }>(`/api/runs?limit=${limit}`);
  return res.runs;
}

export function createRun(
  complaintId: string,
  guardrailsEnabled: boolean,
  executionMode: ExecutionMode = "live",
): Promise<CaseRunRecord> {
  return apiFetch<CaseRunRecord>("/api/runs", {
    method: "POST",
    body: JSON.stringify({
      complaint_id: complaintId,
      guardrails_enabled: guardrailsEnabled,
      execution_mode: executionMode,
    }),
  });
}

export function fetchRun(runId: string): Promise<CaseRunRecord> {
  return apiFetch<CaseRunRecord>(`/api/runs/${encodeURIComponent(runId)}`);
}

export async function fetchRunEvents(
  runId: string,
  afterEventId = 0,
): Promise<RunEvent[]> {
  const res = await apiFetch<{ events: RunEvent[] }>(
    `/api/runs/${encodeURIComponent(runId)}/events?after_event_id=${afterEventId}`,
  );
  return res.events;
}

export function submitGate1(
  runId: string,
  payload: {
    approved: boolean;
    note: string;
    edited_suspect_batches?: string[];
  },
): Promise<CaseRunRecord> {
  return apiFetch<CaseRunRecord>(`/api/runs/${encodeURIComponent(runId)}/gate1`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitNeedInfo(
  runId: string,
  payload: {
    department: string;
    source_note: string;
    record_ref?: string;
  },
): Promise<CaseRunRecord> {
  return apiFetch<CaseRunRecord>(
    `/api/runs/${encodeURIComponent(runId)}/need-info`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function submitGate2(
  runId: string,
  payload: {
    approved: boolean;
    rejection_reason: string;
    edited_report_markdown?: string;
  },
): Promise<CaseRunRecord> {
  return apiFetch<CaseRunRecord>(`/api/runs/${encodeURIComponent(runId)}/gate2`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function submitGate3(
  runId: string,
  payload: {
    verified_by_human: boolean;
    edited_report_markdown?: string;
    note: string;
  },
): Promise<CaseRunRecord> {
  return apiFetch<CaseRunRecord>(`/api/runs/${encodeURIComponent(runId)}/gate3`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchFactoryRecord(
  sourceId: Exclude<SourceId, "OFFLINE">,
  recordId: string,
): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(
    `/api/records/${encodeURIComponent(sourceId)}/${encodeURIComponent(recordId)}`,
  );
}

export async function fetchEvalReports(): Promise<EvalReport[]> {
  const res = await apiFetch<{ reports: EvalReport[] }>("/api/eval-reports");
  return res.reports;
}

export function resetDemoDatabase(): Promise<{
  status: string;
  counts: Record<string, number>;
}> {
  return apiFetch("/api/demo/reset-db", { method: "POST" });
}

export function runOfflineEval(): Promise<{
  status: string;
  report: EvalReport;
  report_path: string;
}> {
  return apiFetch("/api/eval-reports/run-offline", { method: "POST" });
}

export interface RunEventStreamHandlers {
  onEvent: (ev: RunEvent) => void;
  onOpen?: () => void;
  onError?: () => void;
}

/**
 * Subscribe to FastAPI named SSE stream (/api/runs/{run_id}/stream?follow=true).
 * Explicitly registers listeners for all 8 named RunEvent types because EventSource.onmessage
 * does not fire for named SSE events.
 */
export function openRunEventStream(
  runId: string,
  afterEventId: number,
  handlers: RunEventStreamHandlers,
): () => void {
  const baseUrl = getApiBaseUrl();
  const url = `${baseUrl}/api/runs/${encodeURIComponent(runId)}/stream?after_event_id=${afterEventId}&follow=true`;
  const source = new EventSource(url);

  const handleNamedEvent = (rawEvent: Event) => {
    const msg = rawEvent as MessageEvent<string>;
    if (!msg.data) return;
    try {
      const parsed = JSON.parse(msg.data) as RunEvent;
      handlers.onEvent(parsed);
    } catch {
      // Ignore malformed SSE payload
    }
  };

  for (const eventType of RUN_EVENT_TYPES) {
    source.addEventListener(eventType, handleNamedEvent);
  }

  source.onopen = () => {
    handlers.onOpen?.();
  };
  source.onerror = () => {
    handlers.onError?.();
  };

  return () => {
    for (const eventType of RUN_EVENT_TYPES) {
      source.removeEventListener(eventType, handleNamedEvent);
    }
    source.close();
  };
}
