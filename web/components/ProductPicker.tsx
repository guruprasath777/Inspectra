"use client";

import type { ProductSummary } from "@/lib/types";

export function productLabel(product: { id: string; name: string }): string {
  return `${product.id} · ${product.name}`;
}

/**
 * A native select: keyboard, screen reader and touch behaviour come for free,
 * which matters more on a shop-floor terminal than a custom dropdown's looks.
 */
export function ProductPicker({
  id,
  label = "Product",
  products,
  value,
  onChange,
  allowAll = false,
}: {
  id: string;
  label?: string;
  products: ProductSummary[];
  value: string | null;
  onChange: (productId: string | null) => void;
  allowAll?: boolean;
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
        {label}
      </label>
      <select
        id={id}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value || null)}
        disabled={products.length === 0}
        className="min-h-[36px] w-full cursor-pointer rounded-md border border-line bg-card px-2 text-sm text-fg transition-colors duration-200 hover:border-line-strong disabled:cursor-not-allowed disabled:opacity-50"
      >
        {allowAll ? <option value="">All products</option> : null}
        {!allowAll && products.length === 0 ? <option value="">No products defined</option> : null}
        {products.map((product) => (
          <option key={product.id} value={product.id}>
            {productLabel(product)}
          </option>
        ))}
      </select>
    </div>
  );
}
