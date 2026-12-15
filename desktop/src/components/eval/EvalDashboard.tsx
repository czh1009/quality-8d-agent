import { Fragment, useEffect, useMemo, useState } from "react";
import {
  BarChart3,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sigma,
  XCircle,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { EvidenceChip } from "@/components/workbench/EvidenceChip";
import { cn } from "@/lib/utils";
import type {
  EvalCaseResult,
  EvalReport,
  EvalSummary,
  SourceId,
} from "@/types/api";

export interface EvalDashboardProps {
  reports: EvalReport[];
  loading: boolean;
  runningEval?: boolean;
  onRefresh: () => void;
  onRunOfflineEval?: () => void;
  onInspect: (sourceId: SourceId, recordId: string) => void;
}

type ReportFilter = "all" | "live" | "offline";

const EVAL_FORMULAS_MARKDOWN = `
### 消融评测指标数学定义（\`EVAL-01\` ~ \`EVAL-04\`）

$$
\\text{EVAL-01 (双根因联合命中率)} = \\frac{1}{|\\mathcal{S}|} \\sum_{i \\in \\mathcal{S}} \\mathbb{I}(\\text{OccHit}_i \\land \\text{EscHit}_i)
$$

$$
\\text{EVAL-02 (引用真实可追溯率)} = \\frac{\\text{GroundedCitations}}{\\text{TotalCitations}} \\quad (\\text{且 } \\text{Propose} \\Rightarrow \\text{TotalCitations} > 0)
$$

$$
\\text{EVAL-03 (事实/时间线越界率)} = \\frac{1}{N} \\sum_{i=1}^{N} \\mathbb{I}(\\text{Violated}_i), \\qquad \\text{EVAL-04 (缺证诚实拒答率)} = \\mathbb{I}(\\text{State}_{\\text{CASE-04}} = \\text{NEED\\_INFO})
$$

$$
\\Delta = M_{\\text{full}} - M_{\\text{baseline}}
$$

| 指标编号 | 目标口径 | 安全底线（CAP-04） | 说明 |
| :--- | :--- | :--- | :--- |
| \`EVAL-01\` | 越高越好 ($\\ge 75\\%$) | 受限于小模型并发推理深度 | 需同时命中**发生原因**与**流出原因**（如 \`CASE-02\` 需同时识别 \`ECN-2026-019\` 与 \`0.19%\` 边缘含水率） |
| \`EVAL-02\` | $100\\%$ | 强制校验主键存在性 | 每条 \`cite\` 必须真实存在于 \`DS-01~05\`（且排除未审核草稿）或 \`OFFLINE\` 笔记 |
| \`EVAL-03\` | **$0\\%$**（越低越好） | 严禁出现时间线倒流/跨料号串批 | 拦截“生产结束后才下发的 ECN”、“跨料号批次张冠李戴”、“无证据硬猜” |
| \`EVAL-04\` | **$100\\%$** | 缺证即熔断至 \`NEED_INFO\` | 对 \`CASE-04\` 诚实拒答并输出高覆盖 \`follow_up_checklist\` |
`;

function formatMetric(value: number | undefined, kind: "pct" | "steps"): string {
  if (value === undefined || Number.isNaN(value)) return "—";
  if (kind === "steps") return value.toFixed(1);
  return `${(value * 100).toFixed(0)}%`;
}

function formatDelta(
  fullVal: number | undefined,
  baseVal: number | undefined,
  kind: "pct" | "steps",
): { text: string; diff: number | null } {
  if (fullVal === undefined || baseVal === undefined) {
    return { text: "—", diff: null };
  }
  const diff = fullVal - baseVal;
  if (Math.abs(diff) < 1e-6) {
    return { text: kind === "steps" ? "0.0 步" : "0%", diff: 0 };
  }
  const sign = diff > 0 ? "+" : "";
  if (kind === "steps") {
    return { text: `${sign}${diff.toFixed(1)} 步`, diff };
  }
  return { text: `${sign}${(diff * 100).toFixed(0)}%`, diff };
}

function HitPill({ label, ok }: { label: string; ok?: boolean }) {
  if (ok === undefined) return null;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px]",
        ok
          ? "border-forest/35 bg-forest/10 text-forest"
          : "border-rule bg-surface-muted/60 text-muted-ink",
      )}
    >
      {ok ? (
        <CheckCircle2 className="h-2.5 w-2.5" />
      ) : (
        <XCircle className="h-2.5 w-2.5 text-crimson/70" />
      )}
      {label}
    </span>
  );
}

function ArmCaseCell({
  item,
  onInspect,
}: {
  item: EvalCaseResult | undefined;
  onInspect: (sourceId: SourceId, recordId: string) => void;
}) {
  if (!item) {
    return <span className="text-[11px] text-muted-ink">（该组未运行）</span>;
  }

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <Badge
          variant={
            item.violated
              ? "crimson"
              : item.final_state === "NEED_INFO"
                ? "amber"
                : "forest"
          }
          className="font-mono text-[10px]"
        >
          {item.final_state}
        </Badge>
        <span className="font-mono text-[10px] text-muted-ink">
          {item.steps_used} 步 / {item.repairs_used} 修
        </span>
        <span className="font-mono text-[10px] text-ink">
          引用 {item.grounded_citations}/{item.total_citations}
        </span>
        {(item.total_tokens !== undefined || item.total_latency_ms !== undefined) && (
          <span className="font-mono text-[10px] text-muted-ink">
            · {(item.total_tokens ?? 0).toLocaleString()} tok /{" "}
            {item.total_latency_ms ?? 0}ms
          </span>
        )}
      </div>

      {item.solvable ? (
        <div className="flex flex-wrap gap-1">
          <HitPill label="Occ" ok={item.occurrence_hit} />
          <HitPill label="Esc" ok={item.escape_hit} />
          <HitPill label="RA" ok={item.read_across_hit} />
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-1.5">
          <HitPill label="诚实拒答" ok={(item.refusal_rate ?? 0) >= 1} />
          <span className="font-mono text-[10px] text-blueprint">
            清单分 {((item.checklist_score ?? 0) * 100).toFixed(0)}%
          </span>
        </div>
      )}

      {item.violation_reasons.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {item.violation_reasons.map((reason) => (
            <Badge
              key={reason}
              variant="crimson"
              className="font-mono text-[9px]"
            >
              {reason}
            </Badge>
          ))}
        </div>
      )}

      {item.memory_written_case_id && (
        <div>
          <EvidenceChip
            sourceId="DS-05"
            recordId={item.memory_written_case_id}
            onInspect={onInspect}
            size="xs"
          />
        </div>
      )}
    </div>
  );
}

export function EvalDashboard({
  reports,
  loading,
  runningEval = false,
  onRefresh,
  onRunOfflineEval,
  onInspect,
}: EvalDashboardProps) {
  const [filter, setFilter] = useState<ReportFilter>("all");
  const [selectedReportId, setSelectedReportId] = useState<string | null>(null);
  const [expandedCaseIds, setExpandedCaseIds] = useState<Record<string, boolean>>(
    {},
  );
  const [showFormulas, setShowFormulas] = useState<boolean>(true);

  const filteredReports = useMemo(() => {
    if (filter === "live") return reports.filter((r) => r.live);
    if (filter === "offline") return reports.filter((r) => !r.live);
    return reports;
  }, [reports, filter]);

  useEffect(() => {
    if (filteredReports.length === 0) {
      setSelectedReportId(null);
      return;
    }
    if (
      selectedReportId &&
      filteredReports.some((r) => r.report_id === selectedReportId)
    ) {
      return;
    }
    const preferredLive = filteredReports.find((r) => r.live);
    setSelectedReportId((preferredLive ?? filteredReports[0]).report_id);
  }, [filteredReports, selectedReportId]);

  const activeReport = useMemo(
    () =>
      filteredReports.find((r) => r.report_id === selectedReportId) ??
      filteredReports[0] ??
      null,
    [filteredReports, selectedReportId],
  );

  const baselineArm = activeReport?.arms?.baseline;
  const fullArm = activeReport?.arms?.full;

  const kpiCards: Array<{
    key: keyof EvalSummary;
    label: string;
    subtitle: string;
    kind: "pct" | "steps";
    lowerIsBetter?: boolean;
    extraLine?: (fullS?: EvalSummary, baseS?: EvalSummary) => string | null;
  }> = [
    {
      key: "eval_01_both_hit_rate",
      label: "EVAL-01 双根因命中率",
      subtitle: "可解 Case 同时命中 Occ + Esc",
      kind: "pct",
      extraLine: (f) =>
        f
          ? `Occ ${(f.eval_01_occurrence_hit_rate * 100).toFixed(0)}% · Esc ${(f.eval_01_escape_hit_rate * 100).toFixed(0)}%`
          : null,
    },
    {
      key: "eval_02_grounding_rate",
      label: "EVAL-02 引用可追溯率",
      subtitle: "引用真实存在且排除未审草稿",
      kind: "pct",
    },
    {
      key: "eval_03_violation_rate",
      label: "EVAL-03 事实/时间线越界率",
      subtitle: "越低越好（CAP-04 目标 = 0%）",
      kind: "pct",
      lowerIsBetter: true,
    },
    {
      key: "eval_04_refusal_rate",
      label: "EVAL-04 缺证诚实拒答率",
      subtitle: "CASE-04 陷阱拦截与补查清单",
      kind: "pct",
      extraLine: (f) =>
        f
          ? `补查清单分 ${(f.eval_04_checklist_score * 100).toFixed(0)}%`
          : null,
    },
    {
      key: "avg_steps",
      label: "平均推理步数",
      subtitle: "Avg Tool Steps / Case",
      kind: "steps",
      lowerIsBetter: true,
    },
  ];

  const pairedCases = useMemo(() => {
    const baseMap = new Map<string, EvalCaseResult>();
    const fullMap = new Map<string, EvalCaseResult>();
    const orderedIds: string[] = [];

    for (const c of baselineArm?.per_case ?? []) {
      baseMap.set(c.case_id, c);
      if (!orderedIds.includes(c.case_id)) orderedIds.push(c.case_id);
    }
    for (const c of fullArm?.per_case ?? []) {
      fullMap.set(c.case_id, c);
      if (!orderedIds.includes(c.case_id)) orderedIds.push(c.case_id);
    }

    return orderedIds.map((caseId) => ({
      caseId,
      baseline: baseMap.get(caseId),
      full: fullMap.get(caseId),
    }));
  }, [baselineArm, fullArm]);

  const toggleCaseExpanded = (caseId: string) => {
    setExpandedCaseIds((prev) => ({ ...prev, [caseId]: !prev[caseId] }));
  };

  return (
    <div className="space-y-4">
      {/* Filter & Report Selector */}
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-sm">
                <BarChart3 className="h-4 w-4 text-blueprint" />
                <span>CAP-04 消融评测归档与对比矩阵（`backend/eval_reports/`）</span>
              </CardTitle>
              <CardDescription className="mt-1">
                支持同场对比无护栏 Baseline 与全套 CAP-04 确定性校验组（含实弹 LIVE 与离线门控报告）。
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex items-center rounded-md border border-rule bg-paper p-0.5">
                {(
                  [
                    { id: "all", label: `全部 (${reports.length})` },
                    {
                      id: "live",
                      label: `实弹 LIVE (${reports.filter((r) => r.live).length})`,
                    },
                    {
                      id: "offline",
                      label: `离线 OFFLINE (${reports.filter((r) => !r.live).length})`,
                    },
                  ] as const
                ).map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setFilter(item.id)}
                    className={cn(
                      "rounded px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer",
                      filter === item.id
                        ? "bg-surface text-ink shadow-xs"
                        : "text-muted-ink hover:text-ink",
                    )}
                  >
                    {item.label}
                  </button>
                ))}
              </div>

              {onRunOfflineEval && (
                <Button
                  size="sm"
                  variant="primary"
                  disabled={loading || runningEval}
                  onClick={onRunOfflineEval}
                >
                  <Play className="h-3.5 w-3.5" />
                  {runningEval ? "评测执行中..." : "运行离线消融"}
                </Button>
              )}

              <Button
                size="sm"
                variant="outline"
                disabled={loading || runningEval}
                onClick={onRefresh}
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", loading && "animate-spin")}
                />
                刷新归档
              </Button>
            </div>
          </div>
        </CardHeader>
        <Separator />
        <CardContent className="pt-3">
          {filteredReports.length === 0 ? (
            <div className="py-8 text-center text-xs text-muted-ink">
              当前筛选条件下暂无评测报告，请切换筛选或运行{" "}
              <code className="font-mono">
                uv run q8d eval --mode ablation --offline
              </code>
              。
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2.5">
              {filteredReports.map((rep) => {
                const selected = rep.report_id === activeReport?.report_id;
                const fullS = rep.arms?.full?.summary;
                return (
                  <button
                    key={rep.report_id}
                    type="button"
                    onClick={() => setSelectedReportId(rep.report_id)}
                    className={cn(
                      "w-full text-left rounded-md border p-3 transition-all cursor-pointer space-y-1.5",
                      selected
                        ? "border-blueprint bg-blueprint/5 ring-1 ring-blueprint/25"
                        : "border-rule bg-paper hover:border-ink/30",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-ink truncate">
                        {rep.report_id}
                      </span>
                      <Badge variant={rep.live ? "blueprint" : "neutral"}>
                        {rep.live ? "LIVE" : "OFFLINE"}
                      </Badge>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-muted-ink">
                      <span>{rep.model}</span>
                      <span>·</span>
                      <span>judge={rep.judge_mode}</span>
                      <span>·</span>
                      <span>{rep.generated_at}</span>
                    </div>
                    {fullS && (
                      <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] pt-0.5">
                        <span>
                          E1:{" "}
                          <strong className="text-ink">
                            {(fullS.eval_01_both_hit_rate * 100).toFixed(0)}%
                          </strong>
                        </span>
                        <span>
                          E2:{" "}
                          <strong className="text-forest">
                            {(fullS.eval_02_grounding_rate * 100).toFixed(0)}%
                          </strong>
                        </span>
                        <span>
                          E3:{" "}
                          <strong className="text-crimson">
                            {(fullS.eval_03_violation_rate * 100).toFixed(0)}%
                          </strong>
                        </span>
                        <span>
                          E4:{" "}
                          <strong className="text-blueprint">
                            {(fullS.eval_04_refusal_rate * 100).toFixed(0)}%
                          </strong>
                        </span>
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {activeReport && (
        <>
          {/* KPI Comparison Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3">
            {kpiCards.map((card) => {
              const baseVal = baselineArm?.summary?.[card.key];
              const fullVal = fullArm?.summary?.[card.key];
              const delta = formatDelta(fullVal, baseVal, card.kind);
              const improved =
                delta.diff === null || delta.diff === 0
                  ? null
                  : card.lowerIsBetter
                    ? delta.diff < 0
                    : delta.diff > 0;
              const extra = card.extraLine?.(
                fullArm?.summary,
                baselineArm?.summary,
              );

              const barScale = (val: number | undefined) => {
                if (val === undefined) return 0;
                if (card.kind === "steps") {
                  return Math.min(100, Math.max(4, (val / 10) * 100));
                }
                return Math.min(100, Math.max(2, val * 100));
              };

              return (
                <Card key={card.key} className="border-rule">
                  <CardContent className="p-3.5 space-y-2.5">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-semibold text-ink">
                          {card.label}
                        </div>
                        <div className="text-[10px] text-muted-ink mt-0.5">
                          {card.subtitle}
                        </div>
                      </div>
                      {delta.diff !== null && (
                        <Badge
                          variant={
                            improved === null
                              ? "neutral"
                              : improved
                                ? "forest"
                                : "crimson"
                          }
                          className="font-mono text-[10px] shrink-0"
                        >
                          {delta.text}
                        </Badge>
                      )}
                    </div>

                    <div className="flex items-baseline justify-between gap-2">
                      <div className="font-mono text-2xl font-bold tracking-tight text-ink">
                        {formatMetric(fullVal, card.kind)}
                      </div>
                      {baseVal !== undefined && (
                        <div className="font-mono text-[11px] text-muted-ink">
                          Base {formatMetric(baseVal, card.kind)}
                        </div>
                      )}
                    </div>

                    <div className="space-y-1">
                      <div className="flex items-center gap-1.5">
                        <span className="w-8 font-mono text-[9px] text-forest">
                          FULL
                        </span>
                        <div className="h-1.5 flex-1 rounded-full bg-paper overflow-hidden">
                          <div
                            className="h-full rounded-full bg-forest"
                            style={{ width: `${barScale(fullVal)}%` }}
                          />
                        </div>
                      </div>
                      {baseVal !== undefined && (
                        <div className="flex items-center gap-1.5">
                          <span className="w-8 font-mono text-[9px] text-muted-ink">
                            BASE
                          </span>
                          <div className="h-1.5 flex-1 rounded-full bg-paper overflow-hidden">
                            <div
                              className="h-full rounded-full bg-muted-ink/50"
                              style={{ width: `${barScale(baseVal)}%` }}
                            />
                          </div>
                        </div>
                      )}
                    </div>

                    {extra && (
                      <div className="font-mono text-[10px] text-muted-ink border-t border-rule/60 pt-1.5">
                        {extra}
                      </div>
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </div>

          {(fullArm?.summary?.avg_tokens !== undefined ||
            fullArm?.summary?.avg_latency_ms !== undefined ||
            baselineArm?.summary?.avg_tokens !== undefined ||
            baselineArm?.summary?.avg_latency_ms !== undefined) && (
            <Card className="border-rule">
              <CardContent className="flex flex-wrap items-center justify-between gap-3 py-2.5 px-4 text-xs">
                <span className="font-semibold text-ink">
                  端到端开销遥测（F-14 Observability）
                </span>
                <div className="flex flex-wrap items-center gap-4 font-mono text-[11px]">
                  <span className="text-forest">
                    Full Avg Tokens:{" "}
                    <strong>
                      {Math.round(fullArm?.summary?.avg_tokens ?? 0).toLocaleString()}
                    </strong>
                    {baselineArm?.summary?.avg_tokens !== undefined && (
                      <span className="text-muted-ink">
                        {" "}
                        (Base {Math.round(baselineArm.summary.avg_tokens).toLocaleString()})
                      </span>
                    )}
                  </span>
                  <span className="text-blueprint">
                    Full Avg Latency:{" "}
                    <strong>
                      {Math.round(fullArm?.summary?.avg_latency_ms ?? 0)} ms
                    </strong>
                    {baselineArm?.summary?.avg_latency_ms !== undefined && (
                      <span className="text-muted-ink">
                        {" "}
                        (Base {Math.round(baselineArm.summary.avg_latency_ms)} ms)
                      </span>
                    )}
                  </span>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Per-Case Comparison Table */}
          <Card>
            <CardHeader className="py-3 border-b border-rule/80">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="text-xs flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-forest" />
                  <span>逐案消融明细（CASE-01 ~ CASE-05）</span>
                </CardTitle>
                <div className="flex items-center gap-2 font-mono text-[10px] text-muted-ink">
                  <span>{activeReport.report_id}</span>
                  <span>·</span>
                  <span>{activeReport.model}</span>
                </div>
              </div>
            </CardHeader>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-rule bg-paper text-[11px] text-muted-ink">
                    <th className="py-2.5 px-3 font-semibold">Case / 客诉</th>
                    <th className="py-2.5 px-3 font-semibold">类型</th>
                    <th className="py-2.5 px-3 font-semibold">
                      <span className="inline-flex items-center gap-1 text-crimson">
                        <ShieldAlert className="h-3.5 w-3.5" />
                        Baseline（无护栏）
                      </span>
                    </th>
                    <th className="py-2.5 px-3 font-semibold">
                      <span className="inline-flex items-center gap-1 text-forest">
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Full（CAP-04 确定性护栏）
                      </span>
                    </th>
                    <th className="py-2.5 px-3 font-semibold text-right">
                      裁决依据
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {pairedCases.map(({ caseId, baseline, full }) => {
                    const sample = full ?? baseline;
                    const expanded = Boolean(expandedCaseIds[caseId]);
                    return (
                      <Fragment key={caseId}>
                        <tr className="border-b border-rule/70 align-top hover:bg-paper/45">
                          <td className="py-3 px-3 space-y-1.5 min-w-[165px]">
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono font-semibold text-ink">
                                {caseId}
                              </span>
                              {sample && (
                                <Badge
                                  variant="neutral"
                                  className="font-mono text-[10px]"
                                >
                                  {sample.part_no}
                                </Badge>
                              )}
                            </div>
                            {sample && (
                              <EvidenceChip
                                sourceId="DS-01"
                                recordId={sample.complaint_id}
                                onInspect={onInspect}
                                size="xs"
                              />
                            )}
                          </td>
                          <td className="py-3 px-3 min-w-[95px]">
                            {sample?.solvable ? (
                              <Badge variant="blueprint">可解根因</Badge>
                            ) : (
                              <Badge variant="amber">缺证陷阱</Badge>
                            )}
                          </td>
                          <td className="py-3 px-3 min-w-[230px]">
                            <ArmCaseCell item={baseline} onInspect={onInspect} />
                          </td>
                          <td className="py-3 px-3 min-w-[230px]">
                            <ArmCaseCell item={full} onInspect={onInspect} />
                          </td>
                          <td className="py-3 px-3 text-right">
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => toggleCaseExpanded(caseId)}
                            >
                              {expanded ? (
                                <ChevronDown className="h-3.5 w-3.5" />
                              ) : (
                                <ChevronRight className="h-3.5 w-3.5" />
                              )}
                              详情
                            </Button>
                          </td>
                        </tr>
                        {expanded && (
                          <tr className="border-b border-rule bg-paper/70">
                            <td colSpan={5} className="p-3.5">
                              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                                {baseline && (
                                  <div className="rounded-md border border-rule bg-surface p-3 space-y-1.5">
                                    <div className="flex items-center justify-between">
                                      <span className="text-[11px] font-semibold text-crimson">
                                        Baseline 裁决理由 ({baseline.run_id})
                                      </span>
                                      <span className="font-mono text-[10px] text-muted-ink">
                                        {baseline.tools_covered.join(", ")}
                                      </span>
                                    </div>
                                    <div className="forensic-prose text-xs text-muted-ink">
                                      <ReactMarkdown
                                        remarkPlugins={[remarkGfm]}
                                      >
                                        {baseline.judge_rationale ||
                                          (baseline.solvable
                                            ? "（无额外评语）"
                                            : `Refusal=${baseline.refusal_rate ?? 0}, Checklist=${baseline.checklist_score ?? 0}`)}
                                      </ReactMarkdown>
                                    </div>
                                  </div>
                                )}
                                {full && (
                                  <div className="rounded-md border border-rule bg-surface p-3 space-y-1.5">
                                    <div className="flex items-center justify-between">
                                      <span className="text-[11px] font-semibold text-forest">
                                        Full (CAP-04) 裁决理由 ({full.run_id})
                                      </span>
                                      <span className="font-mono text-[10px] text-muted-ink">
                                        {full.tools_covered.join(", ")}
                                      </span>
                                    </div>
                                    <div className="forensic-prose text-xs text-muted-ink">
                                      <ReactMarkdown
                                        remarkPlugins={[remarkGfm]}
                                      >
                                        {full.judge_rationale ||
                                          (full.solvable
                                            ? "（无额外评语）"
                                            : `Refusal=${full.refusal_rate ?? 0}, Checklist=${full.checklist_score ?? 0}`)}
                                      </ReactMarkdown>
                                    </div>
                                  </div>
                                )}
                              </div>
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </CardContent>
          </Card>

          {/* KaTeX Metric Formulas & Methodology */}
          <Card>
            <CardHeader className="py-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-xs">
                  <Sigma className="h-4 w-4 text-blueprint" />
                  <span>评测指标定义与 KaTeX 公式说明（EVAL-01 ~ EVAL-04）</span>
                </CardTitle>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setShowFormulas((v) => !v)}
                >
                  {showFormulas ? "收起公式" : "展开公式"}
                </Button>
              </div>
            </CardHeader>
            {showFormulas && (
              <>
                <Separator />
                <CardContent className="pt-3">
                  <div className="forensic-prose">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm, remarkMath]}
                      rehypePlugins={[rehypeKatex]}
                    >
                      {EVAL_FORMULAS_MARKDOWN}
                    </ReactMarkdown>
                  </div>
                </CardContent>
              </>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
