"use client";

import { CountMarkView } from "@/components/CountMarkView";
import { MarkView } from "@/components/MarkView";
import { useProducts } from "@/lib/useProducts";

/**
 * Zones products are marked zone by zone; count products with free boxes. The product pick
 * lives here so switching between the two kinds swaps the view without losing it.
 */
export default function MarkPage() {
  const { products, productId, setProductId, error } = useProducts();
  const current = products.find((product) => product.id === productId);
  const props = { products, productId, setProductId, productsError: error };
  return current?.mode === "count" ? <CountMarkView {...props} /> : <MarkView {...props} />;
}
