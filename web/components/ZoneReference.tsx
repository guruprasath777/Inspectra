"use client";

import { useMemo, useState } from "react";
import { AlertTriangle, FileJson } from "lucide-react";

import { ZoneCrop } from "@/components/ZoneCrop";
import { ZoneOverlay } from "@/components/ZoneOverlay";
import { apiUrl } from "@/lib/api";
import type { ProductDetail } from "@/lib/types";

/**
 * One product's inspection checklist: where each zone sits on the reference
 * photo, which component it expects, and which parts are look-alikes (§14).
 * Everything comes straight from the product's file in config/products/.
 */
export function ZoneReference({ product }: { product: ProductDetail }) {
  const [selectedZone, setSelectedZone] = useState<string | null>(null);
  const backdrop = product.reference_image?.url ? apiUrl(product.reference_image.url) : null;

  const componentsById = useMemo(
    () => new Map(product.components.map((component) => [component.id, component])),
    [product],
  );

  // How many of each kind of part, and which kinds come in more than one
  // variant — the only places a wrong-part swap can happen.
  const kinds = useMemo(() => {
    const byCategory = new Map<string, { count: number; variants: Set<string> }>();
    for (const component of product.components) {
      const entry = byCategory.get(component.category) ?? { count: 0, variants: new Set<string>() };
      entry.count += 1;
      entry.variants.add(component.variant);
      byCategory.set(component.category, entry);
    }
    return [...byCategory.entries()].map(([category, entry]) => ({
      category,
      count: entry.count,
      variants: [...entry.variants].sort(),
    }));
  }, [product]);
  const lookalikes = kinds.filter((kind) => kind.variants.length > 1);

  const toggleZone = (zoneId: string) => setSelectedZone((current) => (current === zoneId ? null : zoneId));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-start gap-2 rounded-md border border-info-line bg-info-bg px-3 py-2 text-sm text-info">
        <FileJson className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        <p className="leading-snug">
          This checklist comes from <span className="font-mono">config/products/{product.file}</span>. Edit that
          file and this page follows — no restart needed.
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
        <div className="lg:col-span-5">
          <section className="card p-3" aria-labelledby="map-heading">
            <div className="mb-2 flex items-baseline gap-2">
              <h2 id="map-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Zone map
              </h2>
              <span className="tnum ml-auto text-[11px] text-muted-fg">
                {product.reference_image?.name ?? "no reference photo"} · {product.reference_resolution[0]} ×{" "}
                {product.reference_resolution[1]}
              </span>
            </div>
            <ZoneOverlay
              src={backdrop}
              zones={product.zones.map((zone) => ({
                id: zone.id,
                x: zone.x,
                y: zone.y,
                w: zone.w,
                h: zone.h,
                caption: `${zone.location} — ${componentsById.get(zone.expected_component_id)?.name ?? ""}`,
              }))}
              referenceSize={product.reference_resolution}
              focus={product.view_box}
              selectedZone={selectedZone}
              onSelectZone={toggleZone}
              emptyHint="The reference photo isn't in data/images — boxes are drawn against its recorded size."
            />
          </section>
        </div>

        <div className="lg:col-span-7">
          <section className="card" aria-labelledby="checklist-heading">
            <div className="flex items-baseline gap-2 border-b border-line px-3 py-2">
              <h2
                id="checklist-heading"
                className="text-xs font-semibold uppercase tracking-wide text-muted-fg"
              >
                Inspection checklist
              </h2>
              <span className="text-[11px] text-muted-fg">
                {product.zones.length} zones · click one to find it on the photo
              </span>
            </div>
            <div className="overflow-x-auto scrollbar-thin">
              <table className="w-full min-w-[520px] border-collapse text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted-fg">
                    <th scope="col" className="px-3 py-2 font-medium">Zone</th>
                    <th scope="col" className="px-3 py-2 font-medium">Location</th>
                    <th scope="col" className="px-3 py-2 font-medium">Component</th>
                    <th scope="col" className="px-3 py-2 font-medium">Variant</th>
                  </tr>
                </thead>
                <tbody>
                  {product.zones.map((zone) => {
                    const component = componentsById.get(zone.expected_component_id);
                    const selected = selectedZone === zone.id;
                    return (
                      <tr
                        key={zone.id}
                        onClick={() => toggleZone(zone.id)}
                        className={`cursor-pointer border-b border-line/70 transition-colors duration-150 ${
                          selected ? "bg-muted" : "hover:bg-muted/60"
                        }`}
                      >
                        <th scope="row" className="px-3 py-1.5 text-left font-normal">
                          <div className="flex items-center gap-2">
                            {backdrop ? <ZoneCrop src={backdrop} box={zone} className="h-8 w-8 shrink-0" /> : null}
                            <span className="font-mono text-xs font-semibold">{zone.id}</span>
                          </div>
                        </th>
                        <td className="px-3 py-1.5 text-xs text-muted-fg">{zone.location || "—"}</td>
                        <td className="px-3 py-1.5">
                          {component ? (
                            <>
                              <div className="leading-tight">{component.name}</div>
                              <div className="font-mono text-[11px] text-muted-fg">
                                {component.id} · {component.category}
                              </div>
                            </>
                          ) : (
                            <span className="text-xs text-warn">unknown component</span>
                          )}
                        </td>
                        <td className="px-3 py-1.5 font-mono text-xs">{component?.variant ?? "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <section className="card p-3" aria-labelledby="kinds-heading">
          <h2 id="kinds-heading" className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-fg">
            Parts by kind
          </h2>
          <ul className="flex flex-wrap gap-1.5">
            {kinds.map((kind) => (
              <li
                key={kind.category}
                className="rounded border border-line bg-muted px-1.5 py-0.5 font-mono text-[11px]"
              >
                {kind.category} <span className="tnum text-muted-fg">×{kind.count}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[11px] font-medium uppercase tracking-wide text-muted-fg">
            Look-alikes to tell apart
          </p>
          {lookalikes.length > 0 ? (
            <ul className="mt-1 flex flex-col gap-1 text-xs">
              {lookalikes.map((kind) => (
                <li key={kind.category}>
                  <span className="font-medium">{kind.category}:</span>{" "}
                  <span className="font-mono">{kind.variants.join(" vs ")}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-xs text-muted-fg">None — every kind of part has a single variant.</p>
          )}
        </section>

        <section className="card p-3" aria-labelledby="settings-heading">
          <h2 id="settings-heading" className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-fg">
            Pipeline settings
          </h2>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm">
            <div>
              <dt className="text-[11px] text-muted-fg">Match on</dt>
              <dd>{product.match_on === "variant" ? "Exact part (variant)" : "Part type (category)"}</dd>
            </div>
            <div>
              <dt className="text-[11px] text-muted-fg">Camera index</dt>
              <dd className="tnum">{product.settings.default_camera_index}</dd>
            </div>
            <div>
              <dt className="text-[11px] text-muted-fg">Detection threshold</dt>
              <dd className="tnum">{Math.round(product.settings.confidence_threshold * 100)}%</dd>
            </div>
            <div>
              <dt className="text-[11px] text-muted-fg">Accept threshold</dt>
              <dd className="tnum">{Math.round(product.settings.min_accept_confidence * 100)}%</dd>
            </div>
            <div className="col-span-2">
              <dt className="text-[11px] text-muted-fg">Weights</dt>
              <dd className="truncate font-mono text-xs" title={product.settings.fine_tuned_model}>
                {product.settings.fine_tuned_model_exists
                  ? product.settings.fine_tuned_model
                  : `${product.settings.pretrained_model} (pretrained)`}
              </dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
  );
}
