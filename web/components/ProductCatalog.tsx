"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Loader2, Package } from "lucide-react";

import { CountReference } from "@/components/CountReference";
import { ZoneReference } from "@/components/ZoneReference";
import { api, apiUrl } from "@/lib/api";
import type { ProductDetail } from "@/lib/types";
import { useProducts } from "@/lib/useProducts";

export function ProductCatalog() {
  const { list, products, productId, setProductId, error: listError } = useProducts();
  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!productId) return;
    let cancelled = false;
    setDetail(null);
    (async () => {
      try {
        const next = await api.product(productId);
        if (!cancelled) {
          setDetail(next);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load the product");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [productId]);

  const problem = listError ?? error;
  if (problem) {
    return (
      <div role="alert" className="card flex items-start gap-2 border-fail-line bg-fail-bg p-4 text-sm text-fail">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
        {problem}
      </div>
    );
  }

  if (!list) {
    return (
      <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-fg">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
        Loading products…
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {list.errors.length > 0 ? (
        <div role="alert" className="rounded-md border border-fail-line bg-fail-bg px-3 py-2 text-sm text-fail">
          <p className="font-medium">
            {list.errors.length === 1 ? "A product file" : `${list.errors.length} product files`} could not be
            loaded
          </p>
          <ul className="mt-1 list-disc pl-6 font-mono text-xs leading-relaxed">
            {list.errors.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <section aria-labelledby="products-heading">
        <div className="mb-2 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
          <h1 id="products-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
            Products
          </h1>
          <span className="text-[11px] text-muted-fg">
            {products.length} defined · add one by dropping a JSON file into{" "}
            <span className="font-mono">config/products/</span>
          </span>
        </div>

        {products.length === 0 ? (
          <p className="card px-3 py-6 text-center text-xs text-muted-fg">
            No products yet. Copy a file in <span className="font-mono">config/products/</span> and edit it.
          </p>
        ) : (
          <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {products.map((product) => {
              const active = product.id === productId;
              return (
                <li key={product.id}>
                  <button
                    type="button"
                    onClick={() => setProductId(product.id)}
                    aria-pressed={active}
                    className={`flex w-full items-center gap-3 rounded-lg border bg-card p-2 text-left shadow-sm transition-colors duration-200 ${
                      active ? "border-accent bg-muted" : "border-line hover:bg-muted/60"
                    }`}
                  >
                    <span className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded border border-line bg-muted">
                      {product.reference_image?.url ? (
                        <img
                          src={apiUrl(product.reference_image.url)}
                          alt=""
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <Package className="h-5 w-5 text-muted-fg" aria-hidden />
                      )}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-baseline gap-2">
                        <span className="font-mono text-xs font-semibold">{product.id}</span>
                        <span className="truncate text-sm font-medium">{product.name}</span>
                      </span>
                      <span className="mt-0.5 block text-[11px] text-muted-fg">
                        {product.mode === "count"
                          ? `counts ${product.count_total} parts · any pose`
                          : `${product.zone_count} zones · ${product.component_count} components`}
                        {product.issue_count > 0 ? (
                          <span className="text-warn"> · {product.issue_count} to fix</span>
                        ) : null}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {detail ? (
        <section aria-labelledby="product-detail-heading" className="flex flex-col gap-3">
          <div>
            <h2 id="product-detail-heading" className="text-lg font-semibold leading-tight">
              <span className="font-mono text-muted-fg">{detail.id}</span> {detail.name}
            </h2>
            {detail.description ? (
              <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted-fg">{detail.description}</p>
            ) : null}
          </div>
          {detail.mode === "count" ? <CountReference product={detail} /> : <ZoneReference product={detail} />}
        </section>
      ) : productId ? (
        <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted-fg">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
          Loading the checklist…
        </div>
      ) : null}
    </div>
  );
}
