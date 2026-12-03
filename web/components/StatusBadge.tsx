import { AlertTriangle, CheckCircle2, CircleSlash, CopyPlus, Gauge } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { CheckStatus, Overall } from "@/lib/types";

/**
 * Every status carries an icon and a word, never colour alone — a red/green
 * pair is invisible to ~8% of male operators, and this screen's entire job
 * is communicating a verdict.
 */
export const STATUS_META: Record<
  CheckStatus,
  { label: string; short: string; icon: LucideIcon; classes: string; dot: string; explain: string }
> = {
  PASS: {
    label: "Pass",
    short: "OK",
    icon: CheckCircle2,
    classes: "border-pass-line bg-pass-bg text-pass",
    dot: "bg-pass",
    explain: "Expected component detected with enough confidence.",
  },
  MISSING: {
    label: "Missing",
    short: "MISS",
    icon: CircleSlash,
    classes: "border-fail-line bg-fail-bg text-fail",
    dot: "bg-fail",
    explain: "Nothing was detected in this zone.",
  },
  WRONG_COMPONENT: {
    label: "Wrong part",
    short: "WRONG",
    icon: AlertTriangle,
    classes: "border-warn-line bg-warn-bg text-warn",
    dot: "bg-warn",
    explain: "Something was detected, but it is not the expected component.",
  },
  LOW_CONFIDENCE: {
    label: "Low confidence",
    short: "LOW",
    icon: Gauge,
    classes: "border-info-line bg-info-bg text-info",
    dot: "bg-info",
    explain: "The right kind of component was seen, but below the accept threshold.",
  },
  EXTRA: {
    label: "Too many",
    short: "EXTRA",
    icon: CopyPlus,
    classes: "border-warn-line bg-warn-bg text-warn",
    dot: "bg-warn",
    explain: "More were found than the product has: a double detection or a stray part.",
  },
};

export function StatusBadge({
  status,
  size = "md",
  showLabel = true,
}: {
  status: CheckStatus;
  size?: "sm" | "md";
  showLabel?: boolean;
}) {
  const meta = STATUS_META[status];
  const Icon = meta.icon;
  const pad = size === "sm" ? "px-1.5 py-0.5 text-[11px]" : "px-2 py-1 text-xs";
  const icon = size === "sm" ? "h-3 w-3" : "h-3.5 w-3.5";

  return (
    <span
      className={`inline-flex items-center gap-1 rounded border font-medium whitespace-nowrap ${pad} ${meta.classes}`}
      title={meta.explain}
    >
      <Icon className={icon} aria-hidden />
      {showLabel ? meta.label : <span className="sr-only">{meta.label}</span>}
    </span>
  );
}

export function OverallBadge({ overall }: { overall: Overall }) {
  const pass = overall === "PASS";
  const Icon = pass ? CheckCircle2 : AlertTriangle;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-1 text-xs font-semibold ${
        pass ? "border-pass-line bg-pass-bg text-pass" : "border-fail-line bg-fail-bg text-fail"
      }`}
    >
      <Icon className="h-3.5 w-3.5" aria-hidden />
      {pass ? "PASS" : "REJECT"}
    </span>
  );
}
