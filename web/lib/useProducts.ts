import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { ProductList } from "@/lib/types";

const STORAGE_KEY = "inspectra-product";

/**
 * The product catalogue plus the operator's current pick. The pick is
 * remembered in this browser, so the console, the product page and the
 * history all open on the product the operator last worked on.
 */
export function useProducts() {
  const [list, setList] = useState<ProductList | null>(null);
  const [productId, setProductIdState] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const next = await api.products();
        if (cancelled) return;
        let stored: string | null = null;
        try {
          stored = localStorage.getItem(STORAGE_KEY);
        } catch {
          /* storage blocked — fall back to the default product */
        }
        setList(next);
        setProductIdState(
          stored && next.products.some((product) => product.id === stored) ? stored : next.default_product_id,
        );
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load products");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const setProductId = useCallback((id: string) => {
    setProductIdState(id);
    try {
      localStorage.setItem(STORAGE_KEY, id);
    } catch {
      /* private mode — the pick still holds for this page */
    }
  }, []);

  return { list, products: list?.products ?? [], productId, setProductId, error };
}
