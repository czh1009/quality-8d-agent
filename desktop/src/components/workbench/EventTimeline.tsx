import { useEffect, useRef } from "react";
import { motion } from "framer-motion";
import {
  AlertOctagon,
  ArrowRight,
  BookmarkCheck,
  CheckCircle2,
  Database,
  Radio,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  UserCheck,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { inferSourceIdFromRecordId } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { RunEvent, SourceId, VerificationViolation } from "@/types/api";
import { EvidenceChip } from "./EvidenceChip";

export interface EventTimelineProps {
  events: RunEvent[];
  sseLive: boolean;
  busy: boolean;
  onInspect: (sourceId: SourceId, recordId: string) => void;
}

function asViolations(raw: unknown): VerificationViolation[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === "object"))
    .map((item) => ({
      code: String(item.code ?? "VIOLATION"),
      message: String(item.message ?? ""),
      offending_record_id:
        typeof item.offending_record_id === "string" && item.offending_record_id.trim()
          ? item.offending_record_id.trim()
          : null,
    }));
}

export function EventTimeline({
  events,
  sseLive,
  busy,
  onInspect,
}: EventTimelineProps) {
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [events.length]);

  return (
    <Card className="flex flex-col h-[640px]">
      <CardHeader className="shrink-0 border-b border-rule/80 py-3 px-4">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-xs">
            <Terminal className="h-3.5 w-3.5 text-blueprint" />
            <span>SSE 实时取证与护栏拦截时间轴</span>
          </CardTitle>
          <div className="flex items-center gap-1.5">
            {sseLive || busy ? (
              <Badge variant="forest" className="font-mono">
                <Radio className="h-2.5 w-2.5 animate-pulse" />
                SSE LIVE
              </Badge>
            ) : (
              <Badge variant="neutral" className="font-mono">
                {events.length} EVENTS
              </Badge>
            )}
          </div>
        </div>
      </CardHeader>

      <ScrollArea className="flex-1">
        <CardContent className="p-3.5 space-y-2.5">
          {events.length === 0 ? (
            <div className="py-12 text-center text-xs text-muted-ink">
              新建或选择一个 8D 运行任务后，此处将实时流式记录每步取证、校验与门控事件。
            </div>
          ) : (
            events.map((ev, index) => {
              const p = ev.payload ?? {};
              const key = ev.event_id ?? `${ev.step_no}-${ev.event_type}-${index}`;

              return (
                <motion.div
                  key={key}
                  initial={{ opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.16 }}
                  className={cn(
                    "rounded-md border p-2.5 text-xs space-y-1.5",
                    ev.event_type === "VERIFIER_REJECT" &&
                      "border-crimson/40 bg-crimson/6",
                    ev.event_type === "VERIFIER_PASS" &&
                      "border-forest/35 bg-forest/6",
                    ev.event_type === "HUMAN_GATE" &&
                      "border-amber-warn/35 bg-amber-warn/6",
                    ev.event_type === "MEMORY_WRITEBACK" &&
                      "border-blueprint/35 bg-blueprint/6",
                    ev.event_type === "ERROR" &&
                      "border-crimson/50 bg-crimson/10",
                    !["VERIFIER_REJECT", "VERIFIER_PASS", "HUMAN_GATE", "MEMORY_WRITEBACK", "ERROR"].includes(
                      ev.event_type,
                    ) && "border-rule bg-paper/75",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="font-mono text-[10px] rounded bg-ink/8 px-1.5 py-0.5 text-muted-ink">
                        S{ev.step_no}
                      </span>
                      {ev.event_type === "STATE_CHANGE" && (
                        <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-ink">
                          <ArrowRight className="h-3 w-3 text-blueprint" />
                          {String(p.from ?? "INIT")} → {String(p.to ?? "")}
                        </span>
                      )}
                      {ev.event_type === "TOOL_CALL" && (
                        <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-blueprint truncate">
                          <Database className="h-3 w-3 shrink-0" />
                          {String(p.tool ?? "")}
                        </span>
                      )}
                      {ev.event_type === "TOOL_RESULT" && (
                        <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-ink truncate">
                          <CheckCircle2 className="h-3 w-3 shrink-0 text-forest" />
                          {String(p.tool ?? "")}
                          {p.dimension ? (
                            <Badge variant="neutral" className="font-mono text-[9px]">
                              {String(p.dimension)}
                            </Badge>
                          ) : null}
                        </span>
                      )}
                      {ev.event_type === "VERIFIER_PASS" && (
                        <span className="inline-flex items-center gap-1 font-semibold text-forest">
                          <ShieldCheck className="h-3.5 w-3.5" />
                          CAP-04 硬校验通过
                        </span>
                      )}
                      {ev.event_type === "VERIFIER_REJECT" && (
                        <span className="inline-flex items-center gap-1 font-semibold text-crimson">
                          <ShieldAlert className="h-3.5 w-3.5" />
                          CAP-04 拦截驳回 (第 {Number(p.repairs_used ?? 0) + 1} 次)
                        </span>
                      )}
                      {ev.event_type === "HUMAN_GATE" && (
                        <span className="inline-flex items-center gap-1 font-semibold text-amber-warn">
                          <UserCheck className="h-3.5 w-3.5" />
                          人工门控 · {String(p.gate ?? "")}
                        </span>
                      )}
                      {ev.event_type === "MEMORY_WRITEBACK" && (
                        <span className="inline-flex items-center gap-1 font-semibold text-blueprint">
                          <BookmarkCheck className="h-3.5 w-3.5" />
                          CAP-06 记忆写回 DS-05
                        </span>
                      )}
                      {ev.event_type === "ERROR" && (
                        <span className="inline-flex items-center gap-1 font-semibold text-crimson">
                          <AlertOctagon className="h-3.5 w-3.5" />
                          运行异常
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-[9px] text-muted-ink shrink-0">
                      {ev.created_at.slice(11, 19)}
                    </span>
                  </div>

                  {/* Event Details */}
                  {ev.event_type === "STATE_CHANGE" && Boolean(p.reason) && (
                    <p className="text-[11px] text-muted-ink leading-snug">
                      {String(p.reason)}
                    </p>
                  )}

                  {ev.event_type === "TOOL_CALL" && (
                    <pre className="rounded border border-rule bg-surface px-2 py-1 font-mono text-[10px] text-ink/85 overflow-x-auto">
                      {JSON.stringify(p.arguments ?? {})}
                    </pre>
                  )}

                  {ev.event_type === "TOOL_RESULT" && (
                    <div className="flex items-center gap-2 font-mono text-[10px] text-muted-ink">
                      <span>命中记录数: {String(p.count ?? 0)}</span>
                      {p.error ? (
                        <span className="text-crimson">error: {String(p.error)}</span>
                      ) : null}
                    </div>
                  )}

                  {ev.event_type === "VERIFIER_PASS" && (
                    <div className="font-mono text-[10px] text-forest">
                      decision={String(p.decision ?? "")} · 核验引用{" "}
                      {String(p.checked_citations ?? 0)} 条 · 时间线{" "}
                      {String(p.timeline_checked ?? 0)} 条
                    </div>
                  )}

                  {ev.event_type === "VERIFIER_REJECT" && (
                    <div className="space-y-1.5">
                      {asViolations(p.violations).map((v, idx) => {
                        const inferred = v.offending_record_id
                          ? inferSourceIdFromRecordId(v.offending_record_id)
                          : null;
                        return (
                          <div
                            key={`${v.code}-${idx}`}
                            className="rounded border border-crimson/25 bg-surface px-2 py-1.5 space-y-1"
                          >
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge variant="crimson" className="font-mono text-[9px]">
                                {v.code}
                              </Badge>
                              {v.offending_record_id && inferred && inferred !== "OFFLINE" && (
                                <EvidenceChip
                                  sourceId={inferred}
                                  recordId={v.offending_record_id}
                                  onInspect={onInspect}
                                  size="xs"
                                />
                              )}
                            </div>
                            <p className="text-[11px] text-ink/85 leading-snug">
                              {v.message}
                            </p>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {ev.event_type === "HUMAN_GATE" && (
                    <div className="font-mono text-[10px] text-ink/80 space-y-0.5">
                      {typeof p.approved === "boolean" && (
                        <div>
                          审批动作: {p.approved ? "批准放行" : "驳回重查"}
                          {p.note ? ` · ${String(p.note)}` : ""}
                          {p.rejection_reason ? ` · ${String(p.rejection_reason)}` : ""}
                        </div>
                      )}
                      {typeof p.verified_by_human === "boolean" && (
                        <div>
                          verified_by_human={String(p.verified_by_human)}
                          {p.note ? ` · ${String(p.note)}` : ""}
                        </div>
                      )}
                      {p.note_id ? (
                        <div className="flex items-center gap-1.5 pt-0.5">
                          <span>已录入线下证据:</span>
                          <EvidenceChip
                            sourceId="OFFLINE"
                            recordId={String(p.note_id)}
                            onInspect={onInspect}
                            size="xs"
                          />
                        </div>
                      ) : null}
                    </div>
                  )}

                  {ev.event_type === "MEMORY_WRITEBACK" && Boolean(p.case_id) && (
                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      <EvidenceChip
                        sourceId="DS-05"
                        recordId={String(p.case_id)}
                        onInspect={onInspect}
                        size="xs"
                      />
                      <span className="font-mono text-[10px] text-muted-ink">
                        part={String(p.part_no ?? "")}
                      </span>
                    </div>
                  )}

                  {ev.event_type === "ERROR" && (
                    <p className="font-mono text-[10px] text-crimson break-all">
                      {String(p.error ?? JSON.stringify(p))}
                    </p>
                  )}
                </motion.div>
              );
            })
          )}
          <div ref={endRef} />
        </CardContent>
      </ScrollArea>
    </Card>
  );
}
