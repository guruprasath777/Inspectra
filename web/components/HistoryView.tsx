"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, Trash2 } from "lucide-react";

import { ProductPicker } from "@/components/ProductPicker";
import { OverallBadge, STATUS_META } from "@/components/StatusBadge";
import { api } from "@/lib/api";
import { formatDateTime, formatPercent } from "@/lib/format";
import type { CheckStatus, HistorySummary, InspectionRecord } from "@/lib/types";
import { useProducts } from "@/lib/useProducts";

const STATUS_ORDER: CheckStatus[] = ["PASS", "MISSING", "WRONG_COMPONENT", "LOW_CONFIDENCE", "EXTRA"];

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="card px-3 py-2">
      <p className="text-[11px] uppercase tracking-wide text-muted-fg">{label}</p>
      <p className="tnum mt-0.5 text-2xl font-semibold leading-none">{value}</p>
      {hint ? <p className="mt-1 text-[11px] text-muted-fg">{hint}</p> : null}
    </div>
  );
}

/**
 * Run strip: one cell per inspection, oldest left. Verdict is carried by
 * colour AND by the letter in the cell, so it survives a mono print-out or a
 * colour-blind reader.
 */
function RunStrip({ records }: { records: InspectionRecord[] }) {
  const ordered = [...records].reverse().slice(-40);
  if (ordered.length === 0) return null;

  return (
    <div className="card p-3">
      <div className="mb-2 flex items-baseline gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-fg">Recent runs</h2>
        <span className="text-[11px] text-muted-fg">oldest to newest, {ordered.length} shown</span>
      </div>
      <ol className="flex flex-wrap gap-1" aria-label="Verdict of each recent run, oldest first">
        {ordered.map((record) => {
          const pass = record.overall === "PASS";
          return (
            <li key={record.id}>
              <span
                title={`${formatDateTime(record.timestamp)} — ${record.product_name ?? "legacy"} — ${record.overall}`}
                className={`flex h-6 w-6 items-center justify-center rounded border font-mono text-[10px] font-bold ${
                  pass
                    ? "border-pass-line bg-pass-bg text-pass"
                    : "border-fail-line bg-fail-bg text-fail"
                }`}
              >
                {pass ? "P" : "R"}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function ZoneFailureChart({ summary }: { summary: HistorySummary }) {
  const entries = Object.entries(summary.zone_failures);
  if (entries.length === 0) {
    return (
      <div className="card p-3">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-fg">Failures by zone</h2>
        <p className="mt-2 text-xs text-muted-fg">No zone has failed yet.</p>
      </div>
    );
  }
  const max = Math.max(...entries.map(([, count]) => count));

  return (
    <div className="card p-3">
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-fg">
        Failures by zone
      </h2>
      <ul className="flex flex-col gap-1.5">
        {entries.map(([zoneId, count]) => (
          <li key={zoneId} className="flex items-center gap-2">
            <span className="w-9 shrink-0 font-mono text-xs font-semibold">{zoneId}</span>
            <div className="h-3 flex-1 overflow-hidden rounded-sm bg-muted">
              <div
                className="h-full rounded-sm bg-fail"
                style={{ width: `${(count / max) * 100}%` }}
              />
            </div>
            <span className="tnum w-8 shrink-0 text-right text-xs text-muted-fg">{count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function StatusMix({ summary }: { summary: HistorySummary }) {
  const total = STATUS_ORDER.reduce((sum, status) => sum + (summary.status_counts[status] ?? 0), 0);
  if (total === 0) return null;

  return (
    <div className="card p-3">
      <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-fg">
        Zone outcomes
      </h2>
      <div className="flex h-3 overflow-hidden rounded-sm">
        {STATUS_ORDER.map((status) => {
          const count = summary.status_counts[status] ?? 0;
          if (count === 0) return null;
          return (
            <div
              key={status}
              className={STATUS_META[status].dot}
              style={{ width: `${(count / total) * 100}%` }}
              title={`${STATUS_META[status].label}: ${count}`}
            />
          );
        })}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
        {STATUS_ORDER.map((status) => {
          const count = summary.status_counts[status] ?? 0;
          if (count === 0) return null;
          const meta = STATUS_META[status];
          const Icon = meta.icon;
          return (
            <li key={status} className="flex items-center gap-1 text-[11px] text-muted-fg">
              <Icon className="h-3 w-3" style={{ color: `var(--${status === "PASS" ? "pass" : status === "MISSING" ? "fail" : status === "WRONG_COMPONENT" ? "warn" : "info"})` }} aria-hidden />
              {meta.label}
              <span className="tnum font-medium text-fg">{count}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function HistoryView() {
  const { list, products, productId, error: productsError } = useProducts();
  // undefined until the catalogue has loaded; null means every product.
  const [filter, setFilter] = useState<string | null | undefined>(undefined);
  const [records, setRecords] = useState<InspectionRecord[]>([]);
  const [summary, setSummary] = useState<HistorySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);

  // Open on the product the operator last worked on.
  useEffect(() => {
    if (filter === undefined && list) setFilter(productId);
  }, [filter, list, productId]);

  const load = useCallback(async () => {
    if (filter === undefined) return;
    try {
      const [history, stats] = await Promise.all([api.history(100, filter), api.summary(filter)]);
      setRecords(history.records);
      setSummary(stats);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load history");
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    void load();
  }, [load]);

  const clear = useCallback(async () => {
    try {
      await api.clearHistory(filter ?? null);
      setConfirmClear(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not clear history");
    }
  }, [filter, load]);

  const problem = productsError ?? error;
  if (problem) {
    return (
      <div role="alert" className="card border-fail-line bg-fail-bg p-4 text-sm text-fail">
        {problem}
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-fg">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
        Loading history…
      </div>
    );
  }

  const filterName = filter ? (products.find((product) => product.id === filter)?.name ?? filter) : null;

  return (
    <div className="flex flex-col gap-3">
      <div className="max-w-xs">
        <ProductPicker
          id="history-product"
          label="Show history for"
          products={products}
          value={filter ?? null}
          allowAll
          onChange={(id) => {
            setConfirmClear(false);
            setFilter(id);
          }}
        />
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Inspections" value={String(summary?.total ?? 0)} />
        <Stat
          label="Pass rate"
          value={formatPercent(summary?.pass_rate ?? null, 1)}
          hint={summary ? `${summary.passed} passed / ${summary.rejected} rejected` : undefined}
        />
        <Stat label="Rejected" value={String(summary?.rejected ?? 0)} />
        <Stat
          label="Fails most"
          value={Object.keys(summary?.zone_failures ?? {})[0] ?? "—"}
          hint={
            Object.values(summary?.zone_failures ?? {})[0]
              ? `${Object.values(summary!.zone_failures)[0]} failures`
              : "no failures recorded"
          }
        />
      </div>

      <RunStrip records={records} />

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {summary ? <ZoneFailureChart summary={summary} /> : null}
        {summary ? <StatusMix summary={summary} /> : null}
      </div>

      <section className="card" aria-labelledby="log-heading">
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-3 py-2">
          <h2 id="log-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
            Inspection log
          </h2>
          <div className="ml-auto flex items-center gap-2">
            {confirmClear ? (
              <>
                <span className="text-xs text-muted-fg">
                  {filterName ? `Delete every ${filterName} record?` : "Delete every record, for all products?"}
                </span>
                <button
                  type="button"
                  onClick={clear}
                  className="min-h-[32px] rounded-md bg-fail px-2.5 text-xs font-semibold text-white transition-colors duration-200 hover:brightness-110"
                >
                  Delete
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  className="min-h-[32px] rounded-md border border-line px-2.5 text-xs font-medium text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg"
                >
                  Cancel
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmClear(true)}
                disabled={records.length === 0}
                className="flex min-h-[32px] items-center gap-1.5 rounded-md border border-line px-2.5 text-xs font-medium text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden />
                Clear
              </button>
            )}
          </div>
        </div>

        {records.length === 0 ? (
          <p className="px-3 py-6 text-center text-xs text-muted-fg">
            {filterName ? `No ${filterName} inspections recorded yet.` : "No inspections recorded yet."} Runs from
            the console are appended to <span className="font-mono">data/history.jsonl</span>.
          </p>
        ) : (
          <div className="overflow-x-auto scrollbar-thin">
            <table className="w-full min-w-[800px] border-collapse text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted-fg">
                  <th scope="col" className="px-3 py-2 font-medium">When</th>
                  <th scope="col" className="px-3 py-2 font-medium">Product</th>
                  <th scope="col" className="px-3 py-2 font-medium">Verdict</th>
                  <th scope="col" className="px-3 py-2 font-medium">Source</th>
                  <th scope="col" className="px-3 py-2 font-medium">What failed</th>
                  <th scope="col" className="px-3 py-2 font-medium">Time</th>
                </tr>
              </thead>
              <tbody>
                {records.map((record) => {
                  // A zones record fails by zone ("J05"); a count record by the part it counted ("screw 3/4").
                  const failures = [
                    ...record.zones
                      .filter((zone) => zone.status !== "PASS")
                      .map((zone) => ({
                        key: zone.zone_id,
                        text: zone.zone_id,
                        title: `${zone.zone_id}${zone.location ? ` (${zone.location})` : ""}`,
                        status: zone.status as CheckStatus,
                      })),
                    ...(record.counts ?? [])
                      .filter((count) => count.status !== "PASS")
                      .map((count) => ({
                        key: count.label,
                        text: `${count.label} ${count.found}/${count.expected}`,
                        title: count.name,
                        status: count.status as CheckStatus,
                      })),
                  ];
                  return (
                    <tr key={record.id} className="border-b border-line/70 hover:bg-muted/60">
                      <td className="tnum whitespace-nowrap px-3 py-1.5 text-xs">
                        {formatDateTime(record.timestamp)}
                      </td>
                      <td className="px-3 py-1.5">
                        {record.product_id ? (
                          <span className="font-mono text-xs" title={record.product_name}>
                            {record.product_id}
                          </span>
                        ) : (
                          <span className="text-xs text-muted-fg" title="Recorded before products existed">
                            legacy
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-1.5">
                        <OverallBadge overall={record.overall} />
                      </td>
                      <td className="px-3 py-1.5">
                        <span className="font-mono text-xs">
                          {record.source.name ?? record.source.kind}
                        </span>
                        {record.simulated ? (
                          <span className="ml-1.5 rounded border border-warn-line bg-warn-bg px-1 py-0.5 text-[10px] font-medium text-warn">
                            sim
                          </span>
                        ) : null}
                      </td>
                      <td className="px-3 py-1.5">
                        {failures.length === 0 ? (
                          <span className="text-xs text-muted-fg">none</span>
                        ) : (
                          <div className="flex flex-wrap gap-1">
                            {failures.map((failure) => (
                              <span
                                key={failure.key}
                                title={`${failure.title}: ${STATUS_META[failure.status].label}`}
                                className={`rounded border px-1 py-0.5 font-mono text-[10px] font-semibold ${STATUS_META[failure.status].classes}`}
                              >
                                {failure.text}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="tnum px-3 py-1.5 text-xs text-muted-fg">{record.duration_ms} ms</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
