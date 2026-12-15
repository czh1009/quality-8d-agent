import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  Activity,
  BarChart3,
  ClipboardList,
  Database,
  Play,
  RefreshCw,
  RotateCcw,
  Server,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { EvalDashboard } from "@/components/eval/EvalDashboard";
import { StateStepper } from "@/components/StateStepper";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EvidenceChip } from "@/components/workbench/EvidenceChip";
import {
  EvidenceDrawer,
  type EvidenceTarget,
} from "@/components/workbench/EvidenceDrawer";
import { EventTimeline } from "@/components/workbench/EventTimeline";
import { HumanGatePanel } from "@/components/workbench/HumanGatePanel";
import { ReportEditorPanel } from "@/components/workbench/ReportEditorPanel";
import {
  createRun,
  fetchComplaints,
  fetchEvalReports,
  fetchFactoryRecord,
  fetchHealth,
  fetchRun,
  fetchRunEvents,
  fetchRuns,
  getApiBaseUrl,
  openRunEventStream,
  resetDemoDatabase,
  runOfflineEval,
  submitGate1,
  submitGate2,
  submitGate3,
  submitNeedInfo,
} from "@/lib/api";
import { mergeEvents } from "@/lib/events";
import { cn } from "@/lib/utils";
import type {
  BackendStatus,
  CaseRunRecord,
  ComplaintRecord,
  EvalReport,
  ExecutionMode,
  HealthResponse,
  RunEvent,
  SourceId,
} from "@/types/api";

type NavTab = "workbench" | "eval";

function statusBadgeVariant(
  state: BackendStatus["state"] | "browser-online" | "browser-offline",
): "forest" | "amber" | "crimson" | "blueprint" | "neutral" {
  switch (state) {
    case "ready":
    case "reused":
    case "browser-online":
      return "forest";
    case "starting":
      return "blueprint";
    case "error":
    case "browser-offline":
      return "crimson";
    case "stopped":
      return "amber";
    default:
      return "neutral";
  }
}

function statusLabel(
  status: BackendStatus | null,
  health: HealthResponse | null,
  hasBridge: boolean,
): string {
  if (hasBridge && status) {
    if (status.state === "ready") return "侧车就绪";
    if (status.state === "reused") return "复用外部后端";
    if (status.state === "starting") return "拉起中";
    if (status.state === "error") return "启动异常";
    if (status.state === "stopped") return "已停止";
    return "待机";
  }
  return health?.status === "ok" ? "直连就绪" : "后端离线";
}

function getServerReportMarkdown(run: CaseRunRecord | null): string {
  if (!run) return "";
  return run.report_markdown || run.human_edited_markdown || "";
}

export function App() {
  const hasDesktopBridge =
    typeof window !== "undefined" && Boolean(window.desktopBridge);
  const [activeTab, setActiveTab] = useState<NavTab>("workbench");
  const [backendStatus, setBackendStatus] = useState<BackendStatus | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [complaints, setComplaints] = useState<ComplaintRecord[]>([]);
  const [runs, setRuns] = useState<CaseRunRecord[]>([]);
  const [evalReports, setEvalReports] = useState<EvalReport[]>([]);
  const [selectedComplaintId, setSelectedComplaintId] = useState<string | null>(
    null,
  );
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [guardrailsEnabled, setGuardrailsEnabled] = useState<boolean>(true);
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("live");
  const [sseLive, setSseLive] = useState<boolean>(false);
  const [actionBusy, setActionBusy] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [loadingData, setLoadingData] = useState<boolean>(false);
  const [dataError, setDataError] = useState<string | null>(null);
  const [restarting, setRestarting] = useState<boolean>(false);
  const [resettingDemo, setResettingDemo] = useState<boolean>(false);
  const [runningOfflineEval, setRunningOfflineEval] = useState<boolean>(false);
  const [evidenceTarget, setEvidenceTarget] = useState<EvidenceTarget | null>(
    null,
  );
  const [batchProdEndTime, setBatchProdEndTime] = useState<string | null>(null);
  const [rightTab, setRightTab] = useState<"gate" | "report">("gate");
  const [reportDraft, setReportDraft] = useState<string>("");

  const activeRunIdRef = useRef<string | null>(null);
  activeRunIdRef.current = activeRunId;

  const upsertRun = useCallback((nextRun: CaseRunRecord) => {
    setRuns((prev) => {
      const filtered = prev.filter((r) => r.run_id !== nextRun.run_id);
      return [nextRun, ...filtered];
    });
    setActiveRunId(nextRun.run_id);
  }, []);

  const loadWorkspaceData = useCallback(async () => {
    setLoadingData(true);
    setDataError(null);
    try {
      const h = await fetchHealth();
      setHealth(h);
      const [cList, rList, eList] = await Promise.all([
        fetchComplaints(),
        fetchRuns(),
        fetchEvalReports(),
      ]);
      setComplaints(cList);
      setRuns(rList);
      setEvalReports(eList);

      setSelectedComplaintId((prev) => {
        if (prev && cList.some((c) => c.record_id === prev)) return prev;
        return cList[0]?.record_id ?? null;
      });
      setActiveRunId((prev) => {
        if (prev && rList.some((r) => r.run_id === prev)) return prev;
        return rList[0]?.run_id ?? null;
      });
    } catch (err) {
      setHealth(null);
      setDataError(
        err instanceof Error ? err.message : "无法连接本地 FastAPI 后端服务",
      );
    } finally {
      setLoadingData(false);
    }
  }, []);

  useEffect(() => {
    if (!window.desktopBridge) {
      void loadWorkspaceData();
      return;
    }

    let active = true;
    void window.desktopBridge.getBackendStatus().then((initial) => {
      if (!active) return;
      setBackendStatus(initial);
      if (initial.state === "ready" || initial.state === "reused") {
        void loadWorkspaceData();
      }
    });

    const unsubscribe = window.desktopBridge.onBackendStatus((nextStatus) => {
      setBackendStatus(nextStatus);
      if (nextStatus.state === "ready" || nextStatus.state === "reused") {
        void loadWorkspaceData();
      }
    });

    return () => {
      active = false;
      unsubscribe();
    };
  }, [loadWorkspaceData]);

  // Load persisted audit events whenever activeRunId changes
  useEffect(() => {
    if (!activeRunId) {
      setEvents([]);
      return;
    }
    let cancelled = false;
    void fetchRunEvents(activeRunId, 0)
      .then((evList) => {
        if (!cancelled && activeRunIdRef.current === activeRunId) {
          setEvents(evList);
        }
      })
      .catch(() => {
        // Keep current events if transient failure
      });
    return () => {
      cancelled = true;
    };
  }, [activeRunId]);

  const activeRun = useMemo(
    () => runs.find((r) => r.run_id === activeRunId) ?? null,
    [runs, activeRunId],
  );

  const serverReportMarkdown = useMemo(
    () => getServerReportMarkdown(activeRun),
    [activeRun],
  );

  useEffect(() => {
    setReportDraft(serverReportMarkdown);
  }, [activeRun?.run_id, activeRun?.updated_at, serverReportMarkdown]);

  const isReportEditable =
    activeRun?.state === "GATE2_D4" || activeRun?.state === "GATE3_CLOSE";
  const isReportDirty = Boolean(
    activeRun && reportDraft.trim() !== serverReportMarkdown.trim(),
  );

  // Resolve primary work-order prod_end_time for EvidenceDrawer timeline check
  const primaryBatchId = activeRun?.d3_draft?.primary_batch_id ?? null;
  useEffect(() => {
    if (!primaryBatchId) {
      setBatchProdEndTime(null);
      return;
    }
    let cancelled = false;
    void fetchFactoryRecord("DS-02", primaryBatchId)
      .then((wo) => {
        if (!cancelled) {
          const endTs = wo.prod_end_time;
          setBatchProdEndTime(
            typeof endTs === "string" && endTs.trim() ? endTs.trim() : null,
          );
        }
      })
      .catch(() => {
        if (!cancelled) setBatchProdEndTime(null);
      });
    return () => {
      cancelled = true;
    };
  }, [primaryBatchId]);

  const handleSelectComplaint = useCallback(
    (complaintId: string) => {
      setSelectedComplaintId(complaintId);
      setActionError(null);
      const matchingRun = runs.find((r) => r.complaint_id === complaintId);
      setActiveRunId(matchingRun?.run_id ?? null);
    },
    [runs],
  );

  const handleRestartOrRefresh = async () => {
    if (window.desktopBridge) {
      setRestarting(true);
      try {
        const next = await window.desktopBridge.restartBackend();
        setBackendStatus(next);
        if (next.state === "ready" || next.state === "reused") {
          await loadWorkspaceData();
        }
      } finally {
        setRestarting(false);
      }
    } else {
      await loadWorkspaceData();
    }
  };

  const handleInspectEvidence = useCallback(
    (sourceId: SourceId, recordId: string) => {
      setEvidenceTarget({ sourceId, recordId });
    },
    [],
  );

  const runWithSseTracking = useCallback(
    async (
      runId: string,
      action: () => Promise<CaseRunRecord>,
    ): Promise<void> => {
      setActionBusy(true);
      setActionError(null);

      let lastEventId = events.reduce(
        (max, ev) => (ev.event_id && ev.event_id > max ? ev.event_id : max),
        0,
      );
      let closed = false;
      let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
      const streamRef: { close: (() => void) | null } = { close: null };

      const connectStream = () => {
        if (closed) return;
        streamRef.close?.();
        streamRef.close = openRunEventStream(runId, lastEventId, {
          onOpen: () => setSseLive(true),
          onEvent: (ev) => {
            if (ev.event_id && ev.event_id > lastEventId) {
              lastEventId = ev.event_id;
            }
            setEvents((prev) => mergeEvents(prev, [ev]));
          },
          onError: () => {
            setSseLive(false);
            streamRef.close?.();
            streamRef.close = null;
            if (!closed) {
              reconnectTimer = setTimeout(connectStream, 500);
            }
          },
        });
      };

      connectStream();

      try {
        const updatedRun = await action();
        upsertRun(updatedRun);
        const catchup = await fetchRunEvents(runId, lastEventId);
        if (catchup.length > 0) {
          setEvents((prev) => mergeEvents(prev, catchup));
        }
        // Refresh eval/run counts if run reached terminal state
        if (updatedRun.state === "CLOSED") {
          void fetchRuns().then(setRuns).catch(() => {});
        }
      } catch (err) {
        setActionError(
          err instanceof Error ? err.message : "执行操作失败，请检查后端日志",
        );
        try {
          const [latestRun, catchup] = await Promise.all([
            fetchRun(runId),
            fetchRunEvents(runId, lastEventId),
          ]);
          upsertRun(latestRun);
          if (catchup.length > 0) {
            setEvents((prev) => mergeEvents(prev, catchup));
          }
        } catch {
          // Ignore secondary refresh error when backend is offline
        }
      } finally {
        closed = true;
        if (reconnectTimer) clearTimeout(reconnectTimer);
        streamRef.close?.();
        setSseLive(false);
        setActionBusy(false);
      }
    },
    [events, upsertRun],
  );

  const handleStartNewRun = async () => {
    if (!selectedComplaintId) return;
    setActionBusy(true);
    setActionError(null);
    try {
      const created = await createRun(
        selectedComplaintId,
        guardrailsEnabled,
        executionMode,
      );
      upsertRun(created);
      const evList = await fetchRunEvents(created.run_id, 0);
      setEvents(evList);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "创建 8D 任务失败",
      );
    } finally {
      setActionBusy(false);
    }
  };

  const handleResetDemoDb = async () => {
    setResettingDemo(true);
    setActionError(null);
    try {
      await resetDemoDatabase();
      setActiveRunId(null);
      setEvents([]);
      await loadWorkspaceData();
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "重置演示数据库失败",
      );
    } finally {
      setResettingDemo(false);
    }
  };

  const handleRunOfflineEval = async () => {
    setRunningOfflineEval(true);
    setActionError(null);
    try {
      await runOfflineEval();
      const latestReports = await fetchEvalReports();
      setEvalReports(latestReports);
    } catch (err) {
      setActionError(
        err instanceof Error ? err.message : "运行离线消融评测失败",
      );
    } finally {
      setRunningOfflineEval(false);
    }
  };

  const runsForSelectedComplaint = useMemo(
    () => runs.filter((r) => r.complaint_id === selectedComplaintId),
    [runs, selectedComplaintId],
  );

  const activeBadgeState = hasDesktopBridge
    ? (backendStatus?.state ?? "idle")
    : health?.status === "ok"
      ? "browser-online"
      : "browser-offline";

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-paper text-ink">
      {/* Left Graphite Navigation Rail */}
      <aside className="flex w-64 shrink-0 flex-col bg-graphite text-white border-r border-black/30">
        <div className="flex items-center gap-3 px-4 py-4 border-b border-white/10">
          <div className="flex h-9 w-9 items-center justify-center rounded-md border border-white/15 bg-graphite-elevated text-teal-300">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold tracking-tight truncate">
              8D Quality Forensic
            </div>
            <div className="font-mono text-[10px] text-white/55 truncate">
              CAP-01~06 · Tier-2 注塑工作台
            </div>
          </div>
        </div>

        <nav className="flex-1 px-2.5 py-4 space-y-1">
          <div className="px-2 pb-1.5 font-mono text-[10px] uppercase tracking-wider text-white/40">
            Workspace
          </div>
          {(
            [
              {
                id: "workbench",
                label: "工单排查工作台",
                desc: "SSE 取证与三道门控",
                icon: ClipboardList,
              },
              {
                id: "eval",
                label: "消融评测看板",
                desc: "Baseline vs CAP-04",
                icon: BarChart3,
              },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveTab(item.id)}
                className={cn(
                  "relative flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-left transition-colors cursor-pointer",
                  active
                    ? "text-white bg-white/10"
                    : "text-white/65 hover:text-white hover:bg-white/5",
                )}
              >
                {active && (
                  <motion.span
                    layoutId="sidebar-active-indicator"
                    className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-teal-400"
                    transition={{ type: "spring", stiffness: 450, damping: 34 }}
                  />
                )}
                <Icon className="h-4 w-4 shrink-0" />
                <div className="min-w-0">
                  <div className="text-xs font-medium leading-tight">
                    {item.label}
                  </div>
                  <div className="text-[10px] text-white/45 truncate mt-0.5">
                    {item.desc}
                  </div>
                </div>
              </button>
            );
          })}
        </nav>

        {/* Sidecar Backend Controller Panel */}
        <div className="m-2.5 rounded-md border border-white/10 bg-graphite-elevated p-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-medium text-white/90">
              <Server className="h-3.5 w-3.5 text-teal-300" />
              <span>本地 FastAPI 后端</span>
            </div>
            <Badge variant={statusBadgeVariant(activeBadgeState)}>
              {statusLabel(backendStatus, health, hasDesktopBridge)}
            </Badge>
          </div>

          <div className="space-y-1 font-mono text-[10px] text-white/60">
            <div className="flex justify-between gap-2">
              <span>Endpoint</span>
              <span className="text-white/85 truncate">{getApiBaseUrl()}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span>Model</span>
              <span className="text-white/85 truncate">
                {health?.model ?? backendStatus?.model ?? "未连接"}
              </span>
            </div>
            <div className="flex justify-between gap-2">
              <span>API Key</span>
              <span
                className={
                  (health?.has_api_key ?? backendStatus?.hasApiKey)
                    ? "text-teal-300"
                    : "text-amber-300"
                }
              >
                {(health?.has_api_key ?? backendStatus?.hasApiKey) === null ||
                (health?.has_api_key ?? backendStatus?.hasApiKey) === undefined
                  ? "未知"
                  : (health?.has_api_key ?? backendStatus?.hasApiKey)
                    ? "已配置"
                    : "未检测到"}
              </span>
            </div>
            {hasDesktopBridge && backendStatus?.pid && (
              <div className="flex justify-between gap-2">
                <span>Sidecar PID</span>
                <span className="text-white/85">{backendStatus.pid}</span>
              </div>
            )}
          </div>

          {backendStatus?.message && (
            <p className="text-[10px] leading-snug text-white/50 line-clamp-2">
              {backendStatus.message}
            </p>
          )}

          <div className="flex flex-col gap-1.5 pt-0.5">
            <Button
              variant="outline"
              size="sm"
              disabled={restarting || loadingData || resettingDemo}
              onClick={() => void handleRestartOrRefresh()}
              className="w-full h-7 border-white/15 bg-white/5 text-white hover:bg-white/10 hover:text-white text-[11px]"
            >
              <RefreshCw
                className={cn(
                  "h-3 w-3",
                  (restarting || loadingData) && "animate-spin",
                )}
              />
              {hasDesktopBridge ? "重启侧车" : "刷新状态"}
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={resettingDemo || actionBusy || loadingData}
              onClick={() => void handleResetDemoDb()}
              className="w-full h-7 border-white/15 bg-white/5 text-white/85 hover:bg-white/10 hover:text-white text-[11px]"
            >
              <RotateCcw
                className={cn("h-3 w-3", resettingDemo && "animate-spin")}
              />
              {resettingDemo ? "重置中..." : "重置演示库"}
            </Button>
          </div>
        </div>
      </aside>

      {/* Main Drafting Grid Content Area */}
      <div className="flex flex-1 flex-col min-w-0 bg-drafting-grid">
        {/* Top State Machine & Telemetry Bar */}
        <header className="shrink-0 border-b border-rule bg-surface/95 backdrop-blur-xs px-6 py-3">
          <div className="flex items-center justify-between gap-4">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="text-base font-semibold tracking-tight text-ink">
                  {activeTab === "workbench"
                    ? "8D 质量异常与客诉根因排查工作台"
                    : "CAP-04 消融评测与门控证据看板"}
                </h1>
                <Badge variant="blueprint" className="font-mono">
                  Phase 2B · F-15 Demo &amp; Tested
                </Badge>
              </div>
              <div className="mt-1.5">
                <StateStepper currentState={activeRun?.state ?? null} />
              </div>
            </div>

            <div className="flex items-center gap-2.5 shrink-0">
              <div className="flex items-center gap-1.5 rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs">
                <Database className="h-3.5 w-3.5 text-muted-ink" />
                <span className="text-muted-ink">客诉</span>
                <span className="font-mono font-semibold text-ink">
                  {complaints.length}
                </span>
              </div>
              <div className="flex items-center gap-1.5 rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs">
                <Activity className="h-3.5 w-3.5 text-muted-ink" />
                <span className="text-muted-ink">运行</span>
                <span className="font-mono font-semibold text-ink">
                  {runs.length}
                </span>
              </div>
              <div className="flex items-center gap-1.5 rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs">
                <BarChart3 className="h-3.5 w-3.5 text-muted-ink" />
                <span className="text-muted-ink">评测归档</span>
                <span className="font-mono font-semibold text-ink">
                  {evalReports.length}
                </span>
              </div>
            </div>
          </div>
        </header>

        <ScrollArea className="flex-1">
          <main className="p-5 max-w-[1440px] mx-auto space-y-4">
            {dataError && (
              <Card className="border-crimson/35 bg-crimson/5">
                <CardContent className="flex items-center justify-between gap-4 py-3">
                  <div className="text-xs text-crimson">
                    <span className="font-semibold">后端暂未连接：</span>
                    <span className="font-mono">{dataError}</span>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void handleRestartOrRefresh()}
                  >
                    重试连接
                  </Button>
                </CardContent>
              </Card>
            )}

            {actionError && (
              <Card className="border-crimson/40 bg-crimson/6">
                <CardContent className="flex items-center justify-between gap-3 py-2.5 text-xs text-crimson">
                  <div className="flex items-center gap-2">
                    <ShieldAlert className="h-4 w-4 shrink-0" />
                    <span className="font-mono">{actionError}</span>
                  </div>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setActionError(null)}
                  >
                    关闭
                  </Button>
                </CardContent>
              </Card>
            )}

            {activeTab === "workbench" ? (
              <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
                {/* Left Column: DS-01 Complaint Queue + Run Launcher */}
                <div className="xl:col-span-4 space-y-3.5 no-print">
                  <Card>
                    <CardHeader className="pb-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <CardTitle className="text-xs">
                          启动 8D 排查任务
                        </CardTitle>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() =>
                              setExecutionMode((m) =>
                                m === "live" ? "offline_demo" : "live",
                              )
                            }
                            title="切换实弹 LLM 推理或零额度离线演示剧本"
                            className={cn(
                              "inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] transition-colors cursor-pointer",
                              executionMode === "offline_demo"
                                ? "border-amber-warn/40 bg-amber-warn/10 text-amber-warn"
                                : "border-blueprint/35 bg-blueprint/10 text-blueprint",
                            )}
                          >
                            {executionMode === "offline_demo"
                              ? "离线演示剧本"
                              : "实弹 LLM"}
                          </button>
                          <button
                            type="button"
                            onClick={() => setGuardrailsEnabled((v) => !v)}
                            className={cn(
                              "inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] transition-colors cursor-pointer",
                              guardrailsEnabled
                                ? "border-forest/35 bg-forest/10 text-forest"
                                : "border-crimson/35 bg-crimson/10 text-crimson",
                            )}
                          >
                            {guardrailsEnabled ? (
                              <ShieldCheck className="h-3 w-3" />
                            ) : (
                              <ShieldAlert className="h-3 w-3" />
                            )}
                            {guardrailsEnabled
                              ? "CAP-04 护栏: 开启"
                              : "Baseline: 关护栏"}
                          </button>
                        </div>
                      </div>
                      <CardDescription>
                        针对当前选中的客诉建单并生成 24h D3 临时围堵草稿（停在门控 1）。
                      </CardDescription>
                      {executionMode === "offline_demo" && (
                        <div className="rounded border border-amber-warn/30 bg-amber-warn/8 px-2.5 py-1.5 text-[11px] leading-snug text-amber-warn">
                          离线演示模式使用确定性剧本模拟多步取证（零外网/零额度依赖），仍完整经过
                          CAP-04 校验器、SSE 事件流与三道人工门控。
                        </div>
                      )}
                    </CardHeader>
                    <CardContent className="pt-1 flex items-center justify-between gap-2">
                      <div className="font-mono text-xs text-blueprint font-semibold truncate">
                        {selectedComplaintId ?? "未选择客诉"}
                      </div>
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={!selectedComplaintId || actionBusy}
                        onClick={() => void handleStartNewRun()}
                      >
                        <Play className="h-3.5 w-3.5" />
                        {actionBusy ? "执行中..." : "新建 8D 任务"}
                      </Button>
                    </CardContent>
                  </Card>

                  <div className="flex items-center justify-between">
                    <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-ink">
                      DS-01 外部客诉队列
                    </h2>
                    <span className="font-mono text-[11px] text-muted-ink">
                      {complaints.length} CASES
                    </span>
                  </div>

                  <div className="space-y-2">
                    {complaints.map((c, index) => {
                      const isSelected = c.record_id === selectedComplaintId;
                      const relatedRun = runs.find(
                        (r) => r.complaint_id === c.record_id,
                      );
                      return (
                        <motion.div
                          key={c.record_id}
                          initial={{ opacity: 0, y: 4 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.15, delay: index * 0.03 }}
                        >
                          <button
                            type="button"
                            onClick={() => handleSelectComplaint(c.record_id)}
                            className={cn(
                              "w-full text-left rounded-lg border p-3 transition-all cursor-pointer",
                              isSelected
                                ? "border-blueprint bg-surface shadow-sm ring-1 ring-blueprint/25"
                                : "border-rule bg-surface hover:border-ink/30",
                            )}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <div className="flex items-center gap-1.5">
                                <span className="font-mono text-xs font-semibold text-blueprint">
                                  {c.record_id}
                                </span>
                                <Badge variant="neutral" className="font-mono">
                                  {c.part_no}
                                </Badge>
                              </div>
                              {relatedRun ? (
                                <Badge
                                  variant={
                                    relatedRun.state === "NEED_INFO"
                                      ? "amber"
                                      : relatedRun.state === "CLOSED"
                                        ? "forest"
                                        : "blueprint"
                                  }
                                  className="font-mono"
                                >
                                  {relatedRun.state}
                                </Badge>
                              ) : (
                                <Badge variant="neutral">待建单</Badge>
                              )}
                            </div>
                            <p className="mt-1.5 text-xs text-ink leading-relaxed line-clamp-2">
                              {c.defect_symptom_note}
                            </p>
                            <div className="mt-2 flex flex-wrap items-center gap-2.5 font-mono text-[10px] text-muted-ink">
                              <span>BATCH: {c.batch_id}</span>
                              <span>CAV: {c.inspected_cavities}</span>
                              <span>
                                DEFECT: {c.defect_qty}/{c.sample_size}
                              </span>
                            </div>
                          </button>
                        </motion.div>
                      );
                    })}
                  </div>

                  {runsForSelectedComplaint.length > 0 && (
                    <Card>
                      <CardHeader className="py-2.5 px-3.5 border-b border-rule/70">
                        <CardTitle className="text-xs">
                          该客诉历史运行 ({runsForSelectedComplaint.length})
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="p-2 space-y-1">
                        {runsForSelectedComplaint.map((r) => (
                          <button
                            key={r.run_id}
                            type="button"
                            onClick={() => setActiveRunId(r.run_id)}
                            className={cn(
                              "w-full flex items-center justify-between gap-2 rounded px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer",
                              r.run_id === activeRunId
                                ? "bg-blueprint/10 text-blueprint font-semibold"
                                : "hover:bg-paper text-ink",
                            )}
                          >
                            <span className="font-mono text-[11px] truncate">
                              {r.run_id}
                            </span>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <Badge
                                variant={
                                  r.execution_mode === "offline_demo"
                                    ? "amber"
                                    : "blueprint"
                                }
                                className="font-mono text-[9px]"
                              >
                                {r.execution_mode === "offline_demo"
                                  ? "DEMO"
                                  : "LIVE"}
                              </Badge>
                              <Badge
                                variant={
                                  r.guardrails_enabled ? "forest" : "crimson"
                                }
                                className="font-mono text-[9px]"
                              >
                                {r.guardrails_enabled ? "FULL" : "BASE"}
                              </Badge>
                              <Badge variant="neutral" className="font-mono text-[9px]">
                                {r.state}
                              </Badge>
                            </div>
                          </button>
                        ))}
                      </CardContent>
                    </Card>
                  )}
                </div>

                {/* Right Column: Active Run Gates + Report + SSE Timeline */}
                <div className="xl:col-span-8 space-y-4">
                  {activeRun ? (
                    <>
                      {/* Active Run Telemetry Bar */}
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rule bg-surface px-4 py-2.5 no-print">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-ink">
                            {activeRun.run_id}
                          </span>
                          <Badge
                            variant={
                              activeRun.execution_mode === "offline_demo"
                                ? "amber"
                                : "blueprint"
                            }
                            className="font-mono"
                          >
                            {activeRun.execution_mode === "offline_demo"
                              ? "离线演示剧本"
                              : "实弹 LLM"}
                          </Badge>
                          <Badge
                            variant={
                              activeRun.guardrails_enabled ? "forest" : "crimson"
                            }
                            className="font-mono"
                          >
                            {activeRun.guardrails_enabled
                              ? "CAP-04 护栏启用"
                              : "Baseline 无护栏"}
                          </Badge>
                          <EvidenceChip
                            sourceId="DS-01"
                            recordId={activeRun.complaint_id}
                            onInspect={handleInspectEvidence}
                            size="xs"
                          />
                          {activeRun.d3_draft?.primary_batch_id && (
                            <EvidenceChip
                              sourceId="DS-02"
                              recordId={activeRun.d3_draft.primary_batch_id}
                              onInspect={handleInspectEvidence}
                              size="xs"
                            />
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-muted-ink">
                          <span>步数: {activeRun.steps_used}</span>
                          <span>自修复: {activeRun.repairs_used}</span>
                          <span>LLM: {activeRun.llm_calls ?? 0}</span>
                          <span>
                            Tokens: {(activeRun.total_tokens ?? 0).toLocaleString()}
                          </span>
                          <span>
                            耗时: {((activeRun.total_latency_ms ?? 0) / 1000).toFixed(2)}s
                          </span>
                        </div>
                      </div>

                      {activeRun.last_error && (
                        <div className="flex items-start gap-2 rounded-lg border border-crimson/40 bg-crimson/6 px-3.5 py-2.5 text-xs text-crimson">
                          <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
                          <div className="min-w-0">
                            <span className="font-semibold">
                              最近一次上游 LLM 调用异常，状态机已安全回滚至{" "}
                              <code className="font-mono">{activeRun.state}</code>
                              ，可直接点击重试：
                            </span>
                            <span className="font-mono break-all">
                              {activeRun.last_error}
                            </span>
                          </div>
                        </div>
                      )}

                      <div className="grid grid-cols-1 2xl:grid-cols-12 gap-4 items-start">
                        <div className="2xl:col-span-7">
                          <Tabs
                            value={rightTab}
                            onValueChange={(v) =>
                              setRightTab(v === "report" ? "report" : "gate")
                            }
                          >
                            <TabsList className="no-print">
                              <TabsTrigger value="gate">
                                人机协同门控 ({activeRun.state})
                              </TabsTrigger>
                              <TabsTrigger value="report" className="gap-1.5">
                                <span>8D 报告编辑器</span>
                                {isReportDirty && (
                                  <span
                                    title="存在未提交的报告修订"
                                    className="h-2 w-2 rounded-full bg-amber-warn"
                                  />
                                )}
                              </TabsTrigger>
                            </TabsList>

                            <TabsContent value="gate" className="no-print">
                              <HumanGatePanel
                                run={activeRun}
                                busy={actionBusy}
                                isReportDirty={isReportDirty}
                                onOpenReportEditor={() => setRightTab("report")}
                                onInspect={handleInspectEvidence}
                                onSelectComplaint={handleSelectComplaint}
                                onApproveGate1={(payload) =>
                                  runWithSseTracking(activeRun.run_id, () =>
                                    submitGate1(activeRun.run_id, payload),
                                  )
                                }
                                onSubmitNeedInfo={(payload) =>
                                  runWithSseTracking(activeRun.run_id, () =>
                                    submitNeedInfo(activeRun.run_id, payload),
                                  )
                                }
                                onApproveGate2={(payload) =>
                                  runWithSseTracking(activeRun.run_id, () =>
                                    submitGate2(activeRun.run_id, {
                                      ...payload,
                                      edited_report_markdown:
                                        payload.approved && isReportDirty
                                          ? reportDraft
                                          : undefined,
                                    }),
                                  )
                                }
                                onApproveGate3={(payload) =>
                                  runWithSseTracking(activeRun.run_id, () =>
                                    submitGate3(activeRun.run_id, {
                                      ...payload,
                                      edited_report_markdown: isReportDirty
                                        ? reportDraft
                                        : undefined,
                                    }),
                                  )
                                }
                              />
                            </TabsContent>

                            <TabsContent value="report">
                              <ReportEditorPanel
                                run={activeRun}
                                value={reportDraft}
                                isDirty={isReportDirty}
                                editable={isReportEditable}
                                onChange={setReportDraft}
                                onReset={() => setReportDraft(serverReportMarkdown)}
                                onInspect={handleInspectEvidence}
                              />
                            </TabsContent>
                          </Tabs>
                        </div>

                        <div className="2xl:col-span-5 no-print">
                          <EventTimeline
                            events={events}
                            sseLive={sseLive}
                            busy={actionBusy}
                            onInspect={handleInspectEvidence}
                          />
                        </div>
                      </div>
                    </>
                  ) : (
                    <Card>
                      <CardContent className="py-16 text-center space-y-2">
                        <div className="text-sm font-medium text-ink">
                          当前客诉尚未启动 8D 排查任务
                        </div>
                        <p className="text-xs text-muted-ink">
                          点击左侧「新建 8D 任务」按钮创建任务，系统将自动生成 24h D3
                          临时围堵方案并进入门控 1 审批。
                        </p>
                      </CardContent>
                    </Card>
                  )}
                </div>
              </div>
            ) : (
              <EvalDashboard
                reports={evalReports}
                loading={loadingData}
                runningEval={runningOfflineEval}
                onRefresh={() => void loadWorkspaceData()}
                onRunOfflineEval={() => void handleRunOfflineEval()}
                onInspect={handleInspectEvidence}
              />
            )}
          </main>
        </ScrollArea>
      </div>

      {/* Global Forensic Evidence Drawer */}
      <EvidenceDrawer
        target={evidenceTarget}
        activeRun={activeRun}
        batchProdEndTime={batchProdEndTime}
        onClose={() => setEvidenceTarget(null)}
      />
    </div>
  );
}

export default App;
