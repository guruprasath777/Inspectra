"use client";

import { AlertTriangle, CheckCircle2, Clock, FlaskConical } from "lucide-react";

import { STATUS_META } from "@/components/StatusBadge";
import type { CountResult, InspectionRecord } from "@/lib/types";

type Zone = InspectionRecord["zones"][number];

function countReason(count: CountResult): string {
  const place = count.location ? ` (${count.location})` : "";
  switch (count.status) {
    case "MISSING":
      return `${count.name}${place} — found ${count.found} of ${count.expected}, ${count.expected - count.found} missing`;
    case "LOW_CONFIDENCE":
      return `${count.name} — only ${count.found} of ${count.expected} found with confidence, ${count.doubtful} more too faint to count`;
    case "EXTRA":
      return `${count.name} — found ${count.found}, expected ${count.expected}: a double detection or a stray part`;
    default:
      return `${count.name} — ${count.found} of ${count.expected}`;
  }
}

function where(zone: Zone): string {
  return zone.location ? `${zone.zone_id} (${zone.location})` : zone.zone_id;
}

function reasonFor(zone: Zone, record: InspectionRecord): string {
  switch (zone.status) {
    case "MISSING":
      return `${where(zone)} — ${zone.expected_component_name} is missing`;
    case "WRONG_COMPONENT": {
      // Name the part at the level it was checked: the exact variant, or only its kind.
      const wanted =
        record.match_on === "category" ? zone.expected_category : (zone.expected_variant ?? zone.expected_category);
      return `${where(zone)} — expected ${wanted}, found ${zone.detected_class}`;
    }
    case "LOW_CONFIDENCE":
      return `${where(zone)} — ${zone.expected_component_name} seen at only ${Math.round(
        (zone.confidence ?? 0) * 100,
      )}%`;
    default:
      return where(zone);
  }
}

/**
 * The one thing an operator reads from two metres away. Verdict word, colour
 * and icon all carry the same message so none of them is load-bearing alone.
 */
export function VerdictPanel({ record }: { record: InspectionRecord | null }) {
  if (!record) {
    return (
      <section className="card flex min-h-[160px] flex-col items-center justify-center gap-2 p-6 text-center">
        <Clock className="h-6 w-6 text-muted-fg" aria-hidden />
        <p className="text-sm text-muted-fg">No inspection yet</p>
        <p className="max-w-sm text-xs text-muted-fg">
          Pick a product and a source on the left and run an inspection. The verdict lands here.
        </p>
      </section>
    );
  }

  const pass = record.overall === "PASS";
  const counted = record.mode === "count";
  const counts = record.counts ?? [];
  const failures = record.zones.filter((zone) => zone.status !== "PASS");
  const countFailures = counts.filter((count) => count.status !== "PASS");
  const Icon = pass ? CheckCircle2 : AlertTriangle;
  const found = counts.reduce((sum, count) => sum + count.found, 0);
  const expected = counts.reduce((sum, count) => sum + count.expected, 0);

  return (
    <section
      className={`card overflow-hidden border-2 ${pass ? "border-pass-line" : "border-fail-line"}`}
      aria-labelledby="verdict-heading"
    >
      <div className={`p-4 ${pass ? "bg-pass-bg" : "bg-fail-bg"}`}>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <Icon className={`h-9 w-9 shrink-0 ${pass ? "text-pass" : "text-fail"}`} aria-hidden />
          {/* One atomic status message rather than a bare number, so a screen
              reader announces the verdict and its reason together. */}
          <h2
            id="verdict-heading"
            role="status"
            aria-atomic="true"
            className={`font-mono text-3xl font-bold leading-none tracking-tight ${
              pass ? "text-pass" : "text-fail"
            }`}
          >
            {pass ? "PASS" : "REJECT"}
          </h2>

          {record.simulated ? (
            <span
              className="ml-auto flex shrink-0 items-center gap-1.5 rounded border border-warn-line bg-card px-2 py-1 text-[11px] font-medium text-warn"
              title="Detections were invented because the CV stack is not installed. The PASS/FAIL logic itself is real."
            >
              <FlaskConical className="h-3 w-3" aria-hidden />
              Simulated
            </span>
          ) : null}
        </div>

        {record.product_name ? (
          <p className="mt-2 text-sm font-medium leading-tight">{record.product_name}</p>
        ) : null}
        <p className="mt-1 text-xs text-muted-fg">
          {counted
            ? counts.map((count) => `${count.found} of ${count.expected} ${count.label}`).join(" · ") ||
              `${found} of ${expected} parts`
            : pass
              ? `All ${record.zones.length} zones verified`
              : `${failures.length} of ${record.zones.length} zones failed`}
          {" · "}
          <span className="tnum">{record.duration_ms} ms</span>
        </p>
      </div>

      {countFailures.length > 0 ? (
        <ul className="divide-y divide-line">
          {countFailures.map((count) => {
            const meta = STATUS_META[count.status];
            return (
              <li key={count.label} className="flex items-start gap-2 px-4 py-2 text-sm">
                <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${meta.dot}`} aria-hidden />
                <span className="leading-snug">{countReason(count)}</span>
              </li>
            );
          })}
        </ul>
      ) : null}

      {failures.length > 0 ? (
        <ul className="divide-y divide-line">
          {failures.map((zone) => {
            const meta = STATUS_META[zone.status];
            return (
              <li key={zone.zone_id} className="flex items-start gap-2 px-4 py-2 text-sm">
                <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${meta.dot}`} aria-hidden />
                <span className="leading-snug">{reasonFor(zone, record)}</span>
              </li>
            );
          })}
        </ul>
      ) : null}

      {record.notes.length > 0 ? (
        <div className="border-t border-line bg-muted/50 px-4 py-2">
          {record.notes.map((note) => (
            <p key={note} className="text-xs leading-relaxed text-muted-fg">
              {note}
            </p>
          ))}
        </div>
      ) : null}
    </section>
  );
}
