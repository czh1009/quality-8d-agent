import { useEffect, useState } from "react";
import {
  AlertTriangle,
  BookmarkCheck,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FileEdit,
  Layers,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  UserCheck,
  XCircle,
} from "lucide-react";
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
import { inferSourceIdFromRecordId } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { CaseRunRecord, RootCauseItem, SourceId } from "@/types/api";
import { EvidenceChip } from "./EvidenceChip";

const MANDATORY_DIMS = [
  { key: "inspection", label: "DS-01 质检" },
  { key: "production_ecn", label: "DS-02 工单/ECN" },
  { key: "maintenance", label: "DS-03 设备/治具" },
  { key: "iqc", label: "DS-04 来料" },
  { key: "memory", label: "DS-05 历史/横展" },
] as const;

export interface HumanGatePanelProps {
  run: CaseRunRecord;
  busy: boolean;
  onInspect: (sourceId: SourceId, recordId: string) => void;
  onApproveGate1: (payload: {
    approved: boolean;
    note: string;
    edited_suspect_batches?: string[];
  }) => Promise<void>;
  onSubmitNeedInfo: (payload: {
    department: string;
    source_note: string;
    record_ref?: string;
  }) => Promise<void>;
  onApproveGate2: (payload: {
    approved: boolean;
    rejection_reason: string;
  }) => Promise<void>;
  onApproveGate3: (payload: {
    verified_by_human: boolean;
    note: string;
  }) => Promise<void>;
  onSelectComplaint?: (complaintId: string) => void;
  isReportDirty?: boolean;
  onOpenReportEditor?: () => void;
}

function CoverageStrip({ toolsCovered }: { toolsCovered: string[] }) {
  const coveredSet = new Set(toolsCovered);
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {MANDATORY_DIMS.map((d) => {
        const hit = coveredSet.has(d.key);
        return (
          <span
            key={d.key}
            className={cn(
              "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px]",
              hit
                ? "border-forest/30 bg-forest/10 text-forest"
                : "border-rule bg-surface-muted/50 text-muted-ink",
            )}
          >
            {hit ? (
              <CheckCircle2 className="h-2.5 w-2.5" />
            ) : (
              <span className="h-1.5 w-1.5 rounded-full bg-muted-ink/40" />
            )}
            {d.label}
          </span>
        );
      })}
    </div>
  );
}

function CauseList({
  title,
  items,
  tone,
  onInspect,
}: {
  title: string;
  items: RootCauseItem[];
  tone: "occurrence" | "escape";
  onInspect: (sourceId: SourceId, recordId: string) => void;
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-ink">{title}</span>
        <Badge variant={tone === "occurrence" ? "crimson" : "amber"} className="font-mono">
          {items.length} 项
        </Badge>
      </div>
      {items.length === 0 ? (
        <div className="rounded-md border border-dashed border-rule p-3 text-xs text-muted-ink">
          暂无记录条目
        </div>
      ) : (
        items.map((item, idx) => (
          <div
            key={`${tone}-${idx}`}
            className="rounded-md border border-rule bg-paper/70 p-3 space-y-2"
          >
            <div className="flex items-start justify-between gap-2">
              <p className="text-xs font-medium text-ink leading-relaxed">
                {idx + 1}. {item.summary}
              </p>
              <span className="font-mono text-[11px] font-semibold text-blueprint shrink-0">
                {(item.confidence * 100).toFixed(0)}%
              </span>
            </div>
            <div className="h-1 w-full rounded-full bg-rule overflow-hidden">
              <div
                className={cn(
                  "h-full rounded-full",
                  tone === "occurrence" ? "bg-crimson" : "bg-amber-warn",
                )}
                style={{ width: `${Math.min(100, Math.max(4, item.confidence * 100))}%` }}
              />
            </div>
            {item.citations.length > 0 && (
              <div className="space-y-1.5 pt-1">
                {item.citations.map((cit, cIdx) => (
                  <div
                    key={`${cit.source_id}-${cit.record_id}-${cIdx}`}
                    className="rounded border border-rule bg-surface px-2.5 py-1.5 space-y-1"
                  >
                    <div className="flex items-center gap-1.5">
                      <EvidenceChip
                        sourceId={cit.source_id}
                        recordId={cit.record_id}
                        onInspect={onInspect}
                        size="xs"
                      />
                    </div>
                    <p className="text-[11px] text-muted-ink leading-snug">
                      “{cit.excerpt}”
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))
      )}
    </div>
  );
}

export function HumanGatePanel({
  run,
  busy,
  onInspect,
  onApproveGate1,
  onSubmitNeedInfo,
  onApproveGate2,
  onApproveGate3,
  onSelectComplaint,
  isReportDirty = false,
  onOpenReportEditor,
}: HumanGatePanelProps) {
  // Gate 1 local state
  const [batchesText, setBatchesText] = useState("");
  const [gate1Note, setGate1Note] = useState("");

  // NEED_INFO local state
  const [niDept, setNiDept] = useState("注塑车间夜班领班");
  const [niRef, setNiRef] = useState("LOG-NIGHT-0412");
  const [niNote, setNiNote] = useState("");

  // Gate 2 local state
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [rejectReason, setRejectReason] = useState("");

  // Gate 3 local state
  const [verifiedByHuman, setVerifiedByHuman] = useState(true);
  const [gate3Note, setGate3Note] = useState("现场复核实物与单据一致，批准结案归档。");

  useEffect(() => {
    setBatchesText((run.d3_draft?.suspect_batches ?? []).join(", "));
    setGate1Note("");
    setShowRejectBox(false);
    setRejectReason("");
    setVerifiedByHuman(true);
    setNiNote("");
  }, [run.run_id, run.state, run.d3_draft]);

  if (run.state === "GATE1_D3") {
    const d3 = run.d3_draft;
    const parsedBatches = batchesText
      .split(/[,，\n\s]+/)
      .map((s) => s.trim())
      .filter(Boolean);

    return (
      <Card className="border-amber-warn/40">
        <CardHeader className="border-b border-rule/80 bg-amber-warn/6">
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-sm text-amber-warn">
              <UserCheck className="h-4 w-4" />
              <span>门控 1 (Gate 1)：24h D3 临时围堵范围审批</span>
            </CardTitle>
            <Badge variant="amber" className="font-mono">
              HITL GATE 1
            </Badge>
          </div>
          <CardDescription>
            CAP-01 已根据同模具与同原料批号前后 72h 生产记录圈定可疑隔离批次；人工签发后才会进入 D4 多步侦探取证。
          </CardDescription>
        </CardHeader>

        <CardContent className="pt-4 space-y-4">
          {d3 && (
            <>
              <div className="rounded-md border border-rule bg-paper p-3 space-y-1.5">
                <div className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                  D1-D2 5W2H 问题描述
                </div>
                <p className="text-xs leading-relaxed text-ink">{d3.problem_5w2h}</p>
              </div>

              <div className="space-y-1.5">
                <div className="text-xs font-medium text-ink">围堵追溯依据单据</div>
                <div className="flex flex-wrap gap-1.5">
                  {d3.evidence_ids.map((id) => {
                    const src = inferSourceIdFromRecordId(id);
                    if (!src || src === "OFFLINE") {
                      return (
                        <Badge key={id} variant="neutral" className="font-mono">
                          {id}
                        </Badge>
                      );
                    }
                    return (
                      <EvidenceChip
                        key={id}
                        sourceId={src}
                        recordId={id}
                        onInspect={onInspect}
                      />
                    );
                  })}
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="text-xs font-medium text-ink">建议 24h 止血动作</div>
                <ul className="space-y-1 text-xs text-muted-ink list-disc pl-4">
                  {d3.containment_actions.map((act, i) => (
                    <li key={i}>{act}</li>
                  ))}
                </ul>
              </div>
            </>
          )}

          <Separator />

          {onOpenReportEditor && (
            <div
              className={cn(
                "flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2 text-xs",
                isReportDirty
                  ? "border-forest/35 bg-forest/8 text-forest"
                  : "border-rule bg-paper text-muted-ink",
              )}
            >
              <span>
                {isReportDirty
                  ? "已检测到 Tiptap 8D 报告修订，签发结案时将自动提交 edited_report_markdown 持久化。"
                  : "签发归档前，可在 Tiptap 编辑器中对完整 8D 报告终稿做最后润色。"}
              </span>
              <Button size="sm" variant="outline" onClick={onOpenReportEditor}>
                <FileEdit className="h-3.5 w-3.5" />
                {isReportDirty ? "查看 / 继续编辑" : "在 Tiptap 中修订 8D 报告"}
              </Button>
            </div>
          )}

          <div className="space-y-3">
            <div className="space-y-1">
              <label className="text-xs font-medium text-ink">
                可疑隔离批次清单（逗号分隔，可人工增删）
              </label>
              <input
                type="text"
                value={batchesText}
                onChange={(e) => setBatchesText(e.target.value)}
                className="w-full rounded-md border border-rule bg-surface px-3 py-1.5 font-mono text-xs text-ink focus:outline-none focus:ring-2 focus:ring-blueprint/30"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs font-medium text-ink">
                门控 1 审批备注（可选）
              </label>
              <input
                type="text"
                value={gate1Note}
                onChange={(e) => setGate1Note(e.target.value)}
                placeholder="例如：同意隔离上述批次，已通知仓库贴封存条，开始深挖根因"
                className="w-full rounded-md border border-rule bg-surface px-3 py-1.5 text-xs text-ink focus:outline-none focus:ring-2 focus:ring-blueprint/30"
              />
            </div>

            <div className="flex justify-end">
              <Button
                variant="forest"
                disabled={busy}
                onClick={() =>
                  void onApproveGate1({
                    approved: true,
                    note: gate1Note.trim() || "同意围堵范围并启动 D4 排查",
                    edited_suspect_batches:
                      parsedBatches.length > 0 ? parsedBatches : undefined,
                  })
                }
              >
                <CheckCircle2 className="h-4 w-4" />
                {busy ? "D4 多步取证推理中..." : "批准围堵并启动 D4 排查"}
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (run.state === "D4_INVESTIGATE") {
    return (
      <Card className="border-blueprint/40">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm text-blueprint">
            <Clock className="h-4 w-4 animate-spin" />
            <span>D4 侦探多步取证与 CAP-04 校验执行中...</span>
          </CardTitle>
          <CardDescription>
            CAP-02 规划器正在跨 DS-01~DS-05 检索线索并接受确定性校验器硬检查。
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="font-mono text-xs text-muted-ink">
            已用步数: {run.steps_used} / 自修复: {run.repairs_used}
          </div>
          <CoverageStrip toolsCovered={run.tools_covered} />
        </CardContent>
      </Card>
    );
  }

  if (run.state === "NEED_INFO") {
    const d4 = run.d4_submission;
    const violations = run.last_verification?.violations ?? [];

    return (
      <Card className="border-amber-warn/50">
        <CardHeader className="border-b border-rule/80 bg-amber-warn/8">
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-sm text-amber-warn">
              <AlertTriangle className="h-4 w-4" />
              <span>诚实拒答挂起 (NEED_INFO)：证据链不足，禁止无据猜测</span>
            </CardTitle>
            <Badge variant="amber" className="font-mono">
              FM-01 / FM-04 保护触发
            </Badge>
          </div>
          <CardDescription>
            系统已完成当批台账检索但缺少关键线下参数或实验室物理分析证据，请按下方清单核查并录入后断点恢复。
          </CardDescription>
        </CardHeader>

        <CardContent className="pt-4 space-y-4">
          <CoverageStrip toolsCovered={run.tools_covered} />

          {d4?.reasoning_summary && (
            <div className="rounded-md border border-amber-warn/30 bg-paper p-3 text-xs leading-relaxed text-ink">
              <span className="font-semibold text-amber-warn">挂起说明：</span>
              {d4.reasoning_summary}
            </div>
          )}

          {violations.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-xs font-semibold text-crimson">
                CAP-04 最近一次拦截项
              </div>
              {violations.map((v, idx) => (
                <div
                  key={`${v.code}-${idx}`}
                  className="rounded border border-crimson/30 bg-crimson/5 px-3 py-2 text-xs text-crimson"
                >
                  <span className="font-mono font-semibold">[{v.code}]</span>{" "}
                  {v.message}
                </div>
              ))}
            </div>
          )}

          {d4?.excluded_hypotheses && d4.excluded_hypotheses.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-xs font-semibold text-ink">已排除假设</div>
              <ul className="space-y-1 text-xs text-muted-ink list-disc pl-4">
                {d4.excluded_hypotheses.map((h, i) => (
                  <li key={i}>{h}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="space-y-2">
            <div className="text-xs font-semibold text-ink">
              精确现场补查清单 (Follow-Up Checklist)
            </div>
            {(d4?.follow_up_checklist ?? []).length === 0 ? (
              <div className="text-xs text-muted-ink">请参考上方挂起说明补充现场检测记录。</div>
            ) : (
              (d4?.follow_up_checklist ?? []).map((item, idx) => (
                <div
                  key={idx}
                  className="rounded-md border border-rule bg-surface p-3 space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant="amber">{item.department}</Badge>
                    <span className="font-mono text-[10px] text-muted-ink">
                      #{idx + 1}
                    </span>
                  </div>
                  <div className="font-mono text-xs font-semibold text-ink">
                    {item.target_record_or_test}
                  </div>
                  <p className="text-[11px] text-muted-ink leading-snug">
                    {item.reason}
                  </p>
                </div>
              ))
            )}
          </div>

          {run.offline_evidence_notes.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-xs font-semibold text-ink">已录入的线下证据</div>
              <div className="flex flex-wrap gap-1.5">
                {run.offline_evidence_notes.map((n) => (
                  <EvidenceChip
                    key={n.note_id}
                    sourceId="OFFLINE"
                    recordId={n.note_id}
                    onInspect={onInspect}
                  />
                ))}
              </div>
            </div>
          )}

          <Separator />

          <div className="rounded-md border border-blueprint/30 bg-paper p-3.5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs font-semibold text-ink">
                录入现场补查证据并断点恢复 D4 排查
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setNiDept("注塑车间夜班领班 + 质量实验室");
                  setNiRef("LOG-INJ02-0412-N");
                  setNiNote(
                    "调取夜班纸质调机记录：22:30为消除缺料将射胶速度由65mm/s手调提高至88mm/s且未入ERP；实验室切片显示加强筋位置存在高速充模困气发白及熔接痕结合弱；夜班IPQC仅目视首端未做切片与熔接痕倍率镜复核。",
                  );
                }}
              >
                <Sparkles className="h-3 w-3 text-blueprint" />
                填入夜班补查演示记录
              </Button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-muted-ink">
                  责任部门
                </label>
                <input
                  type="text"
                  value={niDept}
                  onChange={(e) => setNiDept(e.target.value)}
                  className="w-full rounded border border-rule bg-surface px-2.5 py-1.5 text-xs text-ink"
                />
              </div>
              <div className="space-y-1">
                <label className="text-[11px] font-medium text-muted-ink">
                  纸质表单 / 报告编号
                </label>
                <input
                  type="text"
                  value={niRef}
                  onChange={(e) => setNiRef(e.target.value)}
                  className="w-full rounded border border-rule bg-surface px-2.5 py-1.5 font-mono text-xs text-ink"
                />
              </div>
            </div>

            <div className="space-y-1">
              <label className="text-[11px] font-medium text-muted-ink">
                补查实证内容（必填）
              </label>
              <textarea
                rows={3}
                value={niNote}
                onChange={(e) => setNiNote(e.target.value)}
                placeholder="输入从车间纸质调机卡或物理切片报告核实到的真实事实..."
                className="w-full rounded border border-rule bg-surface px-2.5 py-1.5 text-xs text-ink"
              />
            </div>

            <div className="flex justify-end">
              <Button
                variant="primary"
                disabled={busy || !niDept.trim() || !niNote.trim()}
                onClick={() =>
                  void onSubmitNeedInfo({
                    department: niDept.trim(),
                    source_note: niNote.trim(),
                    record_ref: niRef.trim() || undefined,
                  })
                }
              >
                <RotateCcw className="h-3.5 w-3.5" />
                {busy ? "断点恢复取证中..." : "提交补查证据并恢复 D4"}
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (run.state === "GATE2_D4") {
    const d4 = run.d4_submission;
    const ver = run.last_verification;

    return (
      <Card className="border-blueprint/35">
        <CardHeader className="border-b border-rule/80 bg-paper">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-sm">
              <ShieldCheck className="h-4 w-4 text-forest" />
              <span>门控 2 (Gate 2)：白箱双根因复核与拍板定案</span>
            </CardTitle>
            <div className="flex items-center gap-1.5">
              {ver ? (
                <Badge variant={ver.passed ? "forest" : "crimson"} className="font-mono">
                  CAP-04 {ver.passed ? "PASS" : "REJECT"} · {ver.checked_citations} 引用 /{" "}
                  {ver.timeline_checked} 时间线
                </Badge>
              ) : (
                <Badge variant="amber" className="font-mono">
                  BASELINE 无护栏模式
                </Badge>
              )}
              <Badge variant="blueprint" className="font-mono">
                HITL GATE 2
              </Badge>
            </div>
          </div>
          <CardDescription>
            {d4?.reasoning_summary || "请核验以下发生原因与流出原因是否与现场实物及原始单据一致。"}
          </CardDescription>
        </CardHeader>

        <CardContent className="pt-4 space-y-4">
          <CoverageStrip toolsCovered={run.tools_covered} />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <CauseList
              title="发生原因 (Occurrence Root Causes)"
              items={d4?.occurrence_causes ?? []}
              tone="occurrence"
              onInspect={onInspect}
            />
            <CauseList
              title="流出原因 (Escape Root Causes)"
              items={d4?.escape_causes ?? []}
              tone="escape"
              onInspect={onInspect}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-md border border-rule bg-paper p-3 space-y-1.5">
              <div className="text-xs font-semibold text-ink">
                已排除假设（时间线/实体剔除）
              </div>
              {(d4?.excluded_hypotheses ?? []).length === 0 ? (
                <p className="text-[11px] text-muted-ink">（无）</p>
              ) : (
                <ul className="space-y-1 text-[11px] text-muted-ink list-disc pl-4">
                  {(d4?.excluded_hypotheses ?? []).map((hyp, i) => (
                    <li key={i}>{hyp}</li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-md border border-rule bg-paper p-3 space-y-1.5">
              <div className="text-xs font-semibold text-ink">
                同工艺姐妹料号横展提示 (Read-Across)
              </div>
              {(d4?.read_across_parts ?? []).length === 0 ? (
                <p className="text-[11px] text-muted-ink">（无共享姐妹料号）</p>
              ) : (
                <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {(d4?.read_across_parts ?? []).map((part) => (
                    <Badge key={part} variant="blueprint" className="font-mono">
                      {part}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </div>

          <Separator />

          {onOpenReportEditor && (
            <div
              className={cn(
                "flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2 text-xs",
                isReportDirty
                  ? "border-forest/35 bg-forest/8 text-forest"
                  : "border-rule bg-paper text-muted-ink",
              )}
            >
              <span>
                {isReportDirty
                  ? "已检测到 Tiptap 8D 报告修订，批准时将自动提交 edited_report_markdown 持久化。"
                  : "如需人工微调 D4 报告措辞或格式，可先前往 Tiptap 编辑器修订后再批准。"}
              </span>
              <Button size="sm" variant="outline" onClick={onOpenReportEditor}>
                <FileEdit className="h-3.5 w-3.5" />
                {isReportDirty ? "查看 / 继续编辑" : "在 Tiptap 中修订 8D 报告"}
              </Button>
            </div>
          )}

          {showRejectBox && (
            <div className="rounded-md border border-crimson/35 bg-crimson/5 p-3 space-y-2">
              <label className="text-xs font-semibold text-crimson">
                驳回指令（将传回 CAP-02 规划器重新调查）
              </label>
              <input
                type="text"
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="例如：请再次核查是否存在同原材料姐妹产线的历史记录或换模前后点检差异"
                className="w-full rounded border border-crimson/30 bg-surface px-2.5 py-1.5 text-xs text-ink"
              />
              <div className="flex justify-end gap-2">
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setShowRejectBox(false)}
                >
                  取消
                </Button>
                <Button
                  size="sm"
                  variant="destructive"
                  disabled={busy || !rejectReason.trim()}
                  onClick={() =>
                    void onApproveGate2({
                      approved: false,
                      rejection_reason: rejectReason.trim(),
                    })
                  }
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  确认驳回重查
                </Button>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2">
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => setShowRejectBox((v) => !v)}
              className="border-crimson/35 text-crimson hover:bg-crimson/8 hover:text-crimson"
            >
              <XCircle className="h-4 w-4" />
              驳回并附指令重查
            </Button>

            <Button
              variant="forest"
              disabled={busy}
              onClick={() =>
                void onApproveGate2({
                  approved: true,
                  rejection_reason: "",
                })
              }
            >
              <CheckCircle2 className="h-4 w-4" />
              {busy ? "正在生成 D5–D7 永久对策..." : "批准双根因并生成 D5–D7 计划"}
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (run.state === "GATE3_CLOSE" || run.state === "DRAFT_D5_7") {
    const plan = run.d5_7_draft;

    return (
      <Card className="border-forest/40">
        <CardHeader className="border-b border-rule/80 bg-forest/6">
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="flex items-center gap-2 text-sm text-forest">
              <ClipboardCheck className="h-4 w-4" />
              <span>门控 3 (Gate 3)：D5–D7 永久对策复核与结案签发</span>
            </CardTitle>
            <Badge variant="forest" className="font-mono">
              HITL GATE 3 · CAP-06 写入门控
            </Badge>
          </div>
          <CardDescription>
            仅当人工勾选 `verified_by_human` 并点击签发结案，系统才会把脱敏经验沉淀至 DS-05 历史档案库。
          </CardDescription>
        </CardHeader>

        <CardContent className="pt-4 space-y-4">
          {plan && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              <div className="rounded-md border border-rule bg-paper p-3 space-y-1.5">
                <div className="text-xs font-semibold text-ink">
                  D5-D6 永久纠正对策
                </div>
                <ul className="space-y-1 text-xs text-muted-ink list-disc pl-4">
                  {plan.permanent_actions.map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-md border border-rule bg-paper p-3 space-y-1.5">
                <div className="text-xs font-semibold text-ink">
                  探测与防错升级
                </div>
                <ul className="space-y-1 text-xs text-muted-ink list-disc pl-4">
                  {plan.detection_upgrades.map((u, i) => (
                    <li key={i}>{u}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-md border border-rule bg-paper p-3 space-y-1.5">
                <div className="text-xs font-semibold text-ink">
                  D7 姐妹料号横展任务 (Read-Across)
                </div>
                {plan.read_across_tasks.length === 0 ? (
                  <p className="text-xs text-muted-ink">（无姐妹料号任务）</p>
                ) : (
                  <div className="space-y-1.5">
                    {plan.read_across_tasks.map((t, i) => (
                      <div
                        key={i}
                        className="rounded border border-rule bg-surface px-2.5 py-1.5 text-[11px]"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold text-blueprint">
                            {t.part_no}
                          </span>
                          <Badge variant="amber" className="font-mono text-[9px]">
                            {t.status ?? "PENDING"}
                          </Badge>
                        </div>
                        <p className="text-muted-ink mt-0.5">{t.action}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-md border border-rule bg-paper p-3 space-y-1.5">
                <div className="text-xs font-semibold text-ink">
                  PFMEA / 控制计划更新
                </div>
                <ul className="space-y-1 text-xs text-muted-ink list-disc pl-4">
                  {plan.pfmea_updates.map((p, i) => (
                    <li key={i}>{p}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <Separator />

          {onOpenReportEditor && (
            <div
              className={cn(
                "flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2 text-xs",
                isReportDirty
                  ? "border-forest/35 bg-forest/8 text-forest"
                  : "border-rule bg-paper text-muted-ink",
              )}
            >
              <span>
                {isReportDirty
                  ? "已检测到 Tiptap 8D 报告修订，签发结案时将自动提交 edited_report_markdown 持久化。"
                  : "签发归档前，可在 Tiptap 编辑器中对完整 8D 报告终稿做最后润色。"}
              </span>
              <Button size="sm" variant="outline" onClick={onOpenReportEditor}>
                <FileEdit className="h-3.5 w-3.5" />
                {isReportDirty ? "查看 / 继续编辑" : "在 Tiptap 中修订 8D 报告"}
              </Button>
            </div>
          )}

          <div className="space-y-3">
            <label className="flex items-start gap-2.5 rounded-md border border-rule bg-paper p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={verifiedByHuman}
                onChange={(e) => setVerifiedByHuman(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-forest"
              />
              <div className="text-xs">
                <div className="font-semibold text-ink">
                  人工确认核实签发 (`verified_by_human = True`)
                </div>
                <div className="text-[11px] text-muted-ink mt-0.5">
                  勾选后结案将自动把本次双根因经验写入 `DS-05`；若不勾选，仅标记结案但不污染历史记忆库。
                </div>
              </div>
            </label>

            <div className="space-y-1">
              <label className="text-xs font-medium text-ink">结案签发备注</label>
              <input
                type="text"
                value={gate3Note}
                onChange={(e) => setGate3Note(e.target.value)}
                className="w-full rounded border border-rule bg-surface px-3 py-1.5 text-xs text-ink"
              />
            </div>

            <div className="flex justify-end">
              <Button
                variant="forest"
                disabled={busy}
                onClick={() =>
                  void onApproveGate3({
                    verified_by_human: verifiedByHuman,
                    note: gate3Note.trim(),
                  })
                }
              >
                <BookmarkCheck className="h-4 w-4" />
                {busy ? "正在签发归档..." : "签发 8D 结案"}
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  // CLOSED (or INTAKE/DRAFT_D3/WRITE_BACK transitional)
  return (
    <Card className="border-forest/40">
      <CardHeader className="border-b border-rule/80 bg-forest/6">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-sm text-forest">
            <CheckCircle2 className="h-4 w-4" />
            <span>8D 调查已闭环结案 ({run.state})</span>
          </CardTitle>
          <Badge variant="forest" className="font-mono">
            CLOSED
          </Badge>
        </div>
        <CardDescription>
          已完成 D1–D8 完整闭环，可在右侧「8D 报告草稿」Tab 查看或复制 Markdown 终稿。
        </CardDescription>
      </CardHeader>

      <CardContent className="pt-4 space-y-4">
        {run.memory_written_case_id ? (
          <div className="rounded-md border border-blueprint/30 bg-blueprint/6 p-3.5 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-blueprint">
                <BookmarkCheck className="h-4 w-4" />
                <span>已写入 DS-05 已验证历史经验库</span>
              </div>
              <EvidenceChip
                sourceId="DS-05"
                recordId={run.memory_written_case_id}
                onInspect={onInspect}
              />
            </div>
            {run.complaint_id === "CMP-2026-002" && onSelectComplaint && (
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-ink">
                <span>
                  可立即切换至 B 线姐妹料号客诉{" "}
                  <code className="font-mono font-semibold">CMP-2026-005 (CONN-HV-805)</code>{" "}
                  验证记忆闭环复用！
                </span>
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => onSelectComplaint("CMP-2026-005")}
                >
                  <Layers className="h-3.5 w-3.5" />
                  跳转 CASE-05 验证复用
                </Button>
              </div>
            )}
          </div>
        ) : (
          <div className="rounded-md border border-rule bg-paper p-3 text-xs text-muted-ink">
            本次结案未勾选 `verified_by_human`，未写入 `DS-05` 历史经验库（符合防脏记忆隔离策略）。
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <CauseList
            title="已定案发生原因"
            items={run.d4_submission?.occurrence_causes ?? []}
            tone="occurrence"
            onInspect={onInspect}
          />
          <CauseList
            title="已定案流出原因"
            items={run.d4_submission?.escape_causes ?? []}
            tone="escape"
            onInspect={onInspect}
          />
        </div>
      </CardContent>
    </Card>
  );
}
