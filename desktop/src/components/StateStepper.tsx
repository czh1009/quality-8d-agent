import { motion } from "framer-motion";
import { cn } from "@/lib/utils";
import type { RunState } from "@/types/api";

interface StepItem {
  key: RunState;
  code: string;
  label: string;
  isGate?: boolean;
}

const PIPELINE_STEPS: StepItem[] = [
  { key: "INTAKE", code: "D1", label: "建档" },
  { key: "DRAFT_D3", code: "D3", label: "围堵草拟" },
  { key: "GATE1_D3", code: "G1", label: "门控1签发", isGate: true },
  { key: "D4_INVESTIGATE", code: "D4", label: "多步取证" },
  { key: "NEED_INFO", code: "NI", label: "缺证挂起", isGate: true },
  { key: "GATE2_D4", code: "G2", label: "门控2定案", isGate: true },
  { key: "DRAFT_D5_7", code: "D5-7", label: "措施横展" },
  { key: "GATE3_CLOSE", code: "G3", label: "门控3结案", isGate: true },
  { key: "WRITE_BACK", code: "D8", label: "经验回写" },
  { key: "CLOSED", code: "OK", label: "已闭环" },
];

const STATE_ORDER: Record<RunState, number> = {
  INTAKE: 0,
  DRAFT_D3: 1,
  GATE1_D3: 2,
  D4_INVESTIGATE: 3,
  NEED_INFO: 4,
  GATE2_D4: 5,
  DRAFT_D5_7: 6,
  GATE3_CLOSE: 7,
  WRITE_BACK: 8,
  CLOSED: 9,
};

export interface StateStepperProps {
  currentState: RunState | null;
}

export function StateStepper({ currentState }: StateStepperProps) {
  const activeIdx = currentState ? STATE_ORDER[currentState] : -1;

  return (
    <div className="flex items-center gap-1.5 overflow-x-auto py-1">
      {PIPELINE_STEPS.map((step, idx) => {
        const isCurrent = currentState === step.key;
        const isSkippedNeedInfo =
          step.key === "NEED_INFO" && activeIdx > STATE_ORDER.NEED_INFO;
        const isDone = activeIdx > idx && !isSkippedNeedInfo;

        return (
          <div key={step.key} className="flex items-center gap-1.5 shrink-0">
            <div
              className={cn(
                "relative flex items-center gap-1.5 rounded border px-2 py-1 text-[11px] transition-colors",
                isCurrent &&
                  step.key === "NEED_INFO" &&
                  "border-amber-warn bg-amber-warn/10 text-amber-warn font-semibold",
                isCurrent &&
                  step.key !== "NEED_INFO" &&
                  "border-blueprint bg-blueprint/10 text-blueprint font-semibold",
                isDone && "border-forest/30 bg-forest/10 text-forest",
                isSkippedNeedInfo &&
                  "border-dashed border-rule bg-surface-muted/50 text-muted-ink/60",
                !isCurrent &&
                  !isDone &&
                  !isSkippedNeedInfo &&
                  "border-rule bg-surface text-muted-ink",
              )}
            >
              {isCurrent && (
                <motion.span
                  layoutId="state-stepper-active"
                  className={cn(
                    "h-1.5 w-1.5 rounded-full",
                    step.key === "NEED_INFO" ? "bg-amber-warn" : "bg-blueprint",
                  )}
                  transition={{ type: "spring", stiffness: 420, damping: 30 }}
                />
              )}
              <span className="font-mono text-[10px] opacity-80">{step.code}</span>
              <span>{step.label}</span>
              {step.isGate && (
                <span className="rounded bg-ink/5 px-1 text-[9px] font-mono">
                  HITL
                </span>
              )}
            </div>
            {idx < PIPELINE_STEPS.length - 1 && (
              <span className="text-[10px] text-rule select-none">/</span>
            )}
          </div>
        );
      })}
    </div>
  );
}
