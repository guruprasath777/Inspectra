"use client";

import { StatusBadge } from "@/components/StatusBadge";
import { ZoneCrop } from "@/components/ZoneCrop";
import type { Box, ZoneStatus } from "@/lib/types";

/** One checklist row: what a zone expects, plus its result once inspected. */
export interface ZoneRow {
  zone_id: string;
  location?: string;
  expected_component_id: string;
  expected_component_name: string;
  expected_category: string;
  expected_variant?: string;
  detected_class: string | null;
  confidence: number | null;
  /** null until the zone has been inspected. */
  status: ZoneStatus | null;
  box: Box | null;
}

function ConfidenceBar({ value, threshold }: { value: number | null; threshold: number }) {
  if (value === null) {
    return <span className="text-xs text-muted-fg">—</span>;
  }
  const pct = Math.round(value * 100);
  const below = value < threshold;
  return (
    <div className="flex items-center gap-2">
      <div
        className="relative h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted"
        role="img"
        aria-label={`Confidence ${pct} percent, accept threshold ${Math.round(threshold * 100)} percent`}
      >
        <div
          className={`absolute inset-y-0 left-0 rounded-full ${below ? "bg-info" : "bg-pass"}`}
          style={{ width: `${pct}%` }}
        />
        <div
          className="absolute inset-y-0 w-px bg-line-strong"
          style={{ left: `${threshold * 100}%` }}
          title={`Accept threshold ${Math.round(threshold * 100)}%`}
        />
      </div>
      <span className={`tnum text-xs ${below ? "text-info" : "text-muted-fg"}`}>{pct}%</span>
    </div>
  );
}

export function ZoneTable({
  zones,
  sourceUrl,
  minAcceptConfidence,
  selectedZone,
  onSelectZone,
}: {
  zones: ZoneRow[];
  sourceUrl: string | null;
  minAcceptConfidence: number;
  selectedZone: string | null;
  onSelectZone: (zoneId: string) => void;
}) {
  return (
    <div className="overflow-x-auto scrollbar-thin">
      <table className="w-full min-w-[680px] border-collapse text-sm">
        <thead>
          <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted-fg">
            <th scope="col" className="px-2 py-2 font-medium">
              Zone
            </th>
            <th scope="col" className="px-2 py-2 font-medium">
              Expected
            </th>
            <th scope="col" className="px-2 py-2 font-medium">
              Detected
            </th>
            <th scope="col" className="px-2 py-2 font-medium">
              Confidence
            </th>
            <th scope="col" className="px-2 py-2 font-medium">
              Status
            </th>
          </tr>
        </thead>
        <tbody>
          {zones.map((zone) => {
            const selected = selectedZone === zone.zone_id;
            return (
              <tr
                key={zone.zone_id}
                onClick={() => onSelectZone(zone.zone_id)}
                className={`cursor-pointer border-b border-line/70 transition-colors duration-150 ${
                  selected ? "bg-muted" : "hover:bg-muted/60"
                }`}
              >
                <th scope="row" className="px-2 py-1.5 text-left font-normal">
                  <div className="flex items-center gap-2">
                    {sourceUrl && zone.box ? (
                      <ZoneCrop src={sourceUrl} box={zone.box} className="h-8 w-8 shrink-0" />
                    ) : (
                      <span className="h-8 w-8 shrink-0 rounded border border-dashed border-line" />
                    )}
                    <div className="leading-tight">
                      <div className="font-mono text-xs font-semibold">{zone.zone_id}</div>
                      {zone.location ? <div className="text-[11px] text-muted-fg">{zone.location}</div> : null}
                    </div>
                  </div>
                </th>
                <td className="px-2 py-1.5">
                  <div className="leading-tight">{zone.expected_component_name}</div>
                  <div className="font-mono text-[11px] text-muted-fg">
                    {zone.expected_variant ?? zone.expected_component_id} · {zone.expected_category}
                  </div>
                </td>
                <td className="px-2 py-1.5 font-mono text-xs">
                  {zone.detected_class ?? (
                    <span className="text-muted-fg">{zone.status === null ? "—" : "nothing"}</span>
                  )}
                </td>
                <td className="px-2 py-1.5">
                  <ConfidenceBar value={zone.confidence} threshold={minAcceptConfidence} />
                </td>
                <td className="px-2 py-1.5">
                  {zone.status ? (
                    <StatusBadge status={zone.status} size="sm" />
                  ) : (
                    <span className="inline-flex items-center rounded border border-line px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap text-muted-fg">
                      Not checked
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
