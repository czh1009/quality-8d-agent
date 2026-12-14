import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium tracking-tight",
  {
    variants: {
      variant: {
        neutral: "border-rule bg-surface-muted text-ink",
        forest: "border-forest/25 bg-forest/10 text-forest",
        crimson: "border-crimson/25 bg-crimson/10 text-crimson",
        amber: "border-amber-warn/25 bg-amber-warn/10 text-amber-warn",
        blueprint: "border-blueprint/25 bg-blueprint/10 text-blueprint",
        dark: "border-white/15 bg-white/10 text-white",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps): React.JSX.Element {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
