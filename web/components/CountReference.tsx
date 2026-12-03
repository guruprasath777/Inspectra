"use client";

import { AlertTriangle, FileJson } from "lucide-react";

import { CountTable } from "@/components/CountTable";
import { ZoneOverlay } from "@/components/ZoneOverlay";
import { apiUrl } from "@/lib/api";
import type { ProductDetail } from "@/lib/types";

/**
 * A count product's checklist: its reference photo and how many of each part a complete
 * one shows. There is no zone map — the part may be photographed in any pose, and the
 * detector counts over the whole frame.
 */
export function CountReference({ product }: { product: ProductDetail }) {
  const backdrop = product.reference_image?.url ? apiUrl(product.reference_image.url) : null;
  const rows = product.counts.map((count) => ({
    label: count.variant,
    name: count.name,
    location: count.location,
    expected: count.expected,
    found: null,
    doubtful: null,
    status: null,
  }));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-start gap-2 rounded-md border border-info-line bg-info-bg px-3 py-2 text-sm text-info">
        <FileJson className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        <p className="leading-snug">
          This checklist comes from <span className="font-mono">config/products/{product.file}</span>. It is checked
          by count: photograph the part in any pose and every listed part must be found the right number of times.
        </p>
      </div>

      {product.issues.length > 0 ? (
        <div role="alert" className="rounded-md border border-warn-line bg-warn-bg px-3 py-2 text-sm text-warn">
          <p className="flex items-center gap-1.5 font-medium">
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden />
            {product.issues.length === 1 ? "1 thing to fix" : `${product.issues.length} things to fix`} in this
            product
          </p>
          <ul className="mt-1 list-disc pl-6 text-xs leading-relaxed">
            {product.issues.map((issue) => (
              <li key={issue.message}>{issue.message}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <section className="card p-3" aria-labelledby="count-photo-heading">
            <div className="mb-2 flex items-baseline gap-2">
              <h2 id="count-photo-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Reference photo
              </h2>
              <span className="ml-auto text-[11px] text-muted-fg">
                {product.reference_image?.name ?? "no reference photo"}
              </span>
            </div>
            <ZoneOverlay
              src={backdrop}
              zones={[]}
              referenceSize={product.reference_resolution}
              emptyHint="No reference photo — set reference_image in the product file."
            />
          </section>
        </div>
        <div className="lg:col-span-6">
          <section className="card" aria-labelledby="count-list-heading">
            <div className="border-b border-line px-3 py-2">
              <h2 id="count-list-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                What is counted
              </h2>
            </div>
            <CountTable rows={rows} />
            <p className="border-t border-line px-3 py-2 text-[11px] leading-relaxed text-muted-fg">
              Fewer than expected is <strong>Missing</strong> (or <strong>Low confidence</strong> when faint
              detections could make up the gap). More than expected is <strong>Too many</strong>. Any of these
              rejects the part.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
