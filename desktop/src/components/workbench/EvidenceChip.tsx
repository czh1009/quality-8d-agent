import { FileSearch } from "lucide-react";
import { cn } from "@/lib/utils";
import type { SourceId } from "@/types/api";

const SOURCE_STYLES: Record<SourceId, string> = {
  "DS-01": "border-blueprint/30 bg-blueprint/8 text-blueprint hover:bg-blueprint/15",
  "DS-02": "border-amber-warn/30 bg-amber-warn/10 text-amber-warn hover:bg-amber-warn/20",
  "DS-03": "border-crimson/30 bg-crimson/8 text-crimson hover:bg-crimson/15",
  "DS-04": "border-forest/30 bg-forest/10 text-forest hover:bg-forest/20",
  "DS-05": "border-ink/25 bg-surface-muted text-ink hover:bg-rule/70",
  OFFLINE: "border-forest/40 bg-forest/12 text-forest hover:bg-forest/20",
};

export interface EvidenceChipProps {
  sourceId: SourceId;
  recordId: string;
  onInspect: (sourceId: SourceId, recordId: string) => void;
  size?: "sm" | "xs";
  className?: string;
}

export function EvidenceChip({
  sourceId,
  recordId,
  onInspect,
  size = "sm",
  className,
}: EvidenceChipProps) {
  return (
    <button
      type="button"
      onClick={() => onInspect(sourceId, recordId)}
      title={`点击溯源原始单据 ${sourceId} / ${recordId}`}
      className={cn(
        "inline-flex items-center gap-1 rounded border font-mono transition-colors cursor-pointer",
        size === "xs" ? "px-1.5 py-0.5 text-[10px]" : "px-2 py-0.5 text-[11px]",
        SOURCE_STYLES[sourceId],
        className,
      )}
    >
      <FileSearch className={size === "xs" ? "h-2.5 w-2.5" : "h-3 w-3"} />
      <span className="font-semibold">{sourceId}</span>
      <span className="opacity-55">:</span>
      <span>{recordId}</span>
    </button>
  );
}
