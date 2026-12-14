import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileWarning,
  ShieldAlert,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { ApiError, fetchFactoryRecord } from "@/lib/api";
import type { CaseRunRecord, SourceId } from "@/types/api";

const SOURCE_META: Record<SourceId, { title: string; subtitle: string }> = {
  "DS-01": {
    title: "DS-01 · 客诉与检验记录",
    subtitle: "complaints_inspection (COMPLAINT / IPQC / OQC)",
  },
  "DS-02": {
    title: "DS-02 · 生产工单与工程变更",
    subtitle: "production_ecn (WORK_ORDER / ECN)",
  },
  "DS-03": {
    title: "DS-03 · 设备/模具/治具日志",
    subtitle: "maintenance_logs (MACHINE / MOLD / JIG)",
  },
  "DS-04": {
    title: "DS-04 · 供应商来料检验台账",
    subtitle: "iqc_materials (IQC)",
  },
  "DS-05": {
    title: "DS-05 · 已验证历史 8D 档案",
    subtitle: "historical_8d_archive (verified_by_human=1)",
  },
  OFFLINE: {
    title: "OFFLINE · 人工补充线下证据",
    subtitle: "need-info 挂起恢复现场记录",
  },
};

const NOTE_FIELDS = new Set([
  "defect_symptom_note",
  "process_param_note",
  "technician_note",
  "inspector_note",
  "symptom_summary",
  "occurrence_root_cause",
  "escape_root_cause",
  "source_note",
]);

export interface EvidenceTarget {
  sourceId: SourceId;
  recordId: string;
}

export interface EvidenceDrawerProps {
  target: EvidenceTarget | null;
  activeRun: CaseRunRecord | null;
  batchProdEndTime: string | null;
  onClose: () => void;
}

function getRecordTimestamp(
  sourceId: SourceId,
  record: Record<string, unknown>,
): string | null {
  if (sourceId === "DS-02") {
    const val = record.prod_start_time;
    return typeof val === "string" && val.trim() ? val.trim() : null;
  }
  if (sourceId === "DS-03" || sourceId === "DS-04") {
    const val = record.event_timestamp;
    return typeof val === "string" && val.trim() ? val.trim() : null;
  }
  return null;
}

export function EvidenceDrawer({
  target,
  activeRun,
  batchProdEndTime,
  onClose,
}: EvidenceDrawerProps) {
  const [record, setRecord] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorInfo, setErrorInfo] = useState<{
    status: number | null;
    message: string;
  } | null>(null);

  useEffect(() => {
    if (!target) {
      setRecord(null);
      setErrorInfo(null);
      return;
    }

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);

    if (target.sourceId === "OFFLINE") {
      const notes = activeRun?.offline_evidence_notes ?? [];
      const matched = notes.find(
        (n) => (n.note_id ?? "").trim() === target.recordId.trim(),
      );
      if (matched) {
        setRecord(matched);
        setErrorInfo(null);
      } else {
        setRecord(null);
        setErrorInfo({
          status: 404,
          message: `未在当前运行记录中找到线下证据 ${target.recordId}`,
        });
      }
      setLoading(false);
      return () => window.removeEventListener("keydown", onKeyDown);
    }

    let cancelled = false;
    setLoading(true);
    setErrorInfo(null);
    setRecord(null);

    void fetchFactoryRecord(target.sourceId, target.recordId)
      .then((data) => {
        if (!cancelled) {
          setRecord(data);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          if (err instanceof ApiError) {
            setErrorInfo({ status: err.status, message: err.message });
          } else {
            setErrorInfo({
              status: null,
              message: err instanceof Error ? err.message : "单据加载失败",
            });
          }
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [target, activeRun, onClose]);

  const meta = target ? SOURCE_META[target.sourceId] : null;
  const recordTs =
    target && record ? getRecordTimestamp(target.sourceId, record) : null;
  const timelineConflict =
    Boolean(batchProdEndTime && recordTs && recordTs > batchProdEndTime);

  const highlightNotes = record
    ? Object.entries(record).filter(
        ([k, v]) => NOTE_FIELDS.has(k) && String(v ?? "").trim().length > 0,
      )
    : [];
  const plainFields = record
    ? Object.entries(record).filter(([k]) => !NOTE_FIELDS.has(k))
    : [];

  return (
    <AnimatePresence>
      {target && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-graphite/45 backdrop-blur-[1px]"
          />

          <motion.aside
            initial={{ x: 460 }}
            animate={{ x: 0 }}
            exit={{ x: 460 }}
            transition={{ type: "spring", stiffness: 380, damping: 34 }}
            className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-rule bg-surface shadow-2xl"
          >
            {/* Header */}
            <div className="flex items-start justify-between gap-3 border-b border-rule bg-paper px-5 py-4">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <Badge variant="blueprint" className="font-mono">
                    {target.sourceId}
                  </Badge>
                  <span className="font-mono text-sm font-semibold text-ink truncate">
                    {target.recordId}
                  </span>
                </div>
                {meta && (
                  <div className="mt-1">
                    <div className="text-xs font-medium text-ink">
                      {meta.title}
                    </div>
                    <div className="font-mono text-[10px] text-muted-ink">
                      {meta.subtitle}
                    </div>
                  </div>
                )}
              </div>
              <Button
                variant="ghost"
                size="icon"
                onClick={onClose}
                aria-label="关闭单据抽屉"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>

            <ScrollArea className="flex-1">
              <div className="p-5 space-y-4">
                {/* Timeline comparison card */}
                {batchProdEndTime && recordTs && (
                  <div
                    className={
                      timelineConflict
                        ? "flex items-start gap-2.5 rounded-md border border-crimson/35 bg-crimson/8 p-3 text-xs text-crimson"
                        : "flex items-start gap-2.5 rounded-md border border-forest/30 bg-forest/8 p-3 text-xs text-forest"
                    }
                  >
                    {timelineConflict ? (
                      <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                    )}
                    <div className="space-y-0.5">
                      <div className="font-semibold">
                        {timelineConflict
                          ? "时间线冲突警告（晚于批次完工入库）"
                          : "时间线核验合法（发生/生效早于或等于完工时间）"}
                      </div>
                      <div className="font-mono text-[11px] opacity-90">
                        单据时间 {recordTs} vs. 主工单完工 {batchProdEndTime}
                      </div>
                    </div>
                  </div>
                )}

                {loading && (
                  <div className="flex items-center gap-2 rounded-md border border-rule bg-paper p-4 text-xs text-muted-ink">
                    <Clock className="h-4 w-4 animate-spin" />
                    <span>正在从只读工厂库查询原始单据...</span>
                  </div>
                )}

                {errorInfo && (
                  <div className="rounded-md border border-crimson/35 bg-crimson/5 p-4 space-y-2">
                    <div className="flex items-center gap-2 text-xs font-semibold text-crimson">
                      {errorInfo.status === 404 ? (
                        <ShieldAlert className="h-4 w-4 shrink-0" />
                      ) : (
                        <FileWarning className="h-4 w-4 shrink-0" />
                      )}
                      <span>
                        {errorInfo.status === 404
                          ? "单据不存在或被安全门控拦截 (404)"
                          : "原始单据加载失败"}
                      </span>
                    </div>
                    <p className="font-mono text-[11px] text-ink/80 leading-relaxed">
                      {errorInfo.message}
                    </p>
                    {target.sourceId === "DS-05" && errorInfo.status === 404 && (
                      <p className="text-[11px] text-muted-ink">
                        说明：`DS-05` 仅开放经过人工签字核实（`verified_by_human=1`）的历史归档，未审核草稿（如{" "}
                        <code className="font-mono">8D-2026-DRAFT-99</code>
                        ）已被系统隔离禁止读取。
                      </p>
                    )}
                  </div>
                )}

                {record && (
                  <>
                    {highlightNotes.length > 0 && (
                      <div className="space-y-2.5">
                        <div className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                          非结构化现场备注 / 根因摘要
                        </div>
                        {highlightNotes.map(([key, val]) => (
                          <div
                            key={key}
                            className="rounded-md border border-blueprint/25 bg-paper p-3 space-y-1"
                          >
                            <div className="font-mono text-[10px] font-semibold text-blueprint">
                              {key}
                            </div>
                            <p className="text-xs leading-relaxed text-ink whitespace-pre-wrap">
                              {String(val)}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}

                    <Separator />

                    <div className="space-y-2">
                      <div className="font-mono text-[10px] uppercase tracking-wider text-muted-ink">
                        结构化台账字段 ({plainFields.length})
                      </div>
                      <div className="overflow-hidden rounded-md border border-rule">
                        <table className="w-full text-xs">
                          <tbody className="divide-y divide-rule">
                            {plainFields.map(([key, val]) => (
                              <tr key={key} className="bg-surface">
                                <td className="w-40 bg-paper/70 px-3 py-2 font-mono text-[11px] text-muted-ink align-top">
                                  {key}
                                </td>
                                <td className="px-3 py-2 font-mono text-[11px] text-ink break-all">
                                  {val === null || val === undefined || val === ""
                                    ? "—"
                                    : String(val)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </>
                )}
              </div>
            </ScrollArea>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
}
