"use client";

import { StatusBadge } from "@/components/StatusBadge";
import type { CountStatus } from "@/lib/types";

/** One row of a count product's checklist: what to count, plus the result once inspected. */
export interface CountRow {
  label: string;
  name: string;
  location: string;
  expected: number;
  /** null until inspected. */
  found: number | null;
  doubtful: number | null;
  status: CountStatus | null;
}

/**
 * The checklist for a count product (config/products, "mode": "count"). Each part is
 * counted over the whole frame, so a row is "how many", not "where".
 */
export function CountTable({ rows }: { rows: CountRow[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line text-[11px] uppercase tracking-wide text-muted-fg">
            <th scope="col" className="px-3 py-2 font-medium">
              Part
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Where
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Found
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Doubtful
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Status
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <tr key={row.label}>
              <td className="px-3 py-2">
                <div className="font-medium leading-tight">{row.name}</div>
                <div className="font-mono text-[11px] text-muted-fg">{row.label}</div>
              </td>
              <td className="px-3 py-2 text-xs text-muted-fg">{row.location || "—"}</td>
              <td className="tnum px-3 py-2 text-right font-mono">
                {row.found === null ? "—" : row.found} / {row.expected}
              </td>
              <td className="tnum px-3 py-2 text-right font-mono text-muted-fg">
                {row.doubtful ? row.doubtful : "—"}
              </td>
              <td className="px-3 py-2">
                {row.status ? (
                  <StatusBadge status={row.status} size="sm" />
                ) : (
                  <span className="text-xs text-muted-fg">Not inspected</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
