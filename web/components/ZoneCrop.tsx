"use client";

import { useEffect, useState } from "react";

import type { Box } from "@/lib/types";

const cache = new Map<string, [number, number]>();

/**
 * A per-zone thumbnail cut straight out of the full frame with CSS
 * background positioning — no server-side cropping, no extra requests
 * (the browser reuses the already-cached full image), and it works at
 * Tier 0 where the backend cannot decode images at all.
 */
export function ZoneCrop({ src, box, className }: { src: string; box: Box; className?: string }) {
  const [size, setSize] = useState<[number, number] | null>(() => cache.get(src) ?? null);

  useEffect(() => {
    const cached = cache.get(src);
    if (cached) {
      setSize(cached);
      return;
    }
    let cancelled = false;
    const img = new Image();
    img.onload = () => {
      if (cancelled) return;
      const dims: [number, number] = [img.naturalWidth, img.naturalHeight];
      cache.set(src, dims);
      setSize(dims);
    };
    img.src = src;
    return () => {
      cancelled = true;
    };
  }, [src]);

  if (!size) {
    return <div className={`animate-pulse rounded border border-line bg-muted ${className ?? ""}`} />;
  }

  const [naturalW, naturalH] = size;
  // Percentage background-position is relative to (image - container), so a
  // zone as wide as the frame would divide by zero.
  const px = naturalW > box.w ? (box.x / (naturalW - box.w)) * 100 : 0;
  const py = naturalH > box.h ? (box.y / (naturalH - box.h)) * 100 : 0;

  return (
    <div
      className={`rounded border border-line bg-muted bg-no-repeat ${className ?? ""}`}
      style={{
        backgroundImage: `url(${src})`,
        backgroundSize: `${(naturalW / box.w) * 100}% ${(naturalH / box.h) * 100}%`,
        backgroundPosition: `${px}% ${py}%`,
      }}
      role="img"
      aria-label={`Zone crop at ${box.x},${box.y}`}
    />
  );
}
