"use client";

import { useEffect, useRef, useState } from "react";
import { ImageOff } from "lucide-react";

import type { Box, CheckStatus } from "@/lib/types";

export interface OverlayZone extends Box {
  id: string;
  status?: CheckStatus;
  caption?: string;
  /** Text on the box's tag; the id by default. */
  label?: string;
  /** Stroke colour, overriding the status colour (the Identify tab colours by class). */
  color?: string;
}

/*
 * Fixed colours, not theme tokens: the overlay sits on a photo rather than on
 * the page, so it has to read on a light floor and on a black part in either
 * theme. Bright strokes over a dark halo manage both. The hues match the
 * status badges.
 */
const STROKE: Record<CheckStatus | "idle", string> = {
  PASS: "#34d399",
  MISSING: "#f87171",
  WRONG_COMPONENT: "#fbbf24",
  LOW_CONFIDENCE: "#a78bfa",
  EXTRA: "#fbbf24",
  idle: "#ffffff",
};
const HALO = "rgba(15, 23, 42, 0.6)";
const LABEL_TEXT = "#0f172a";

/**
 * Draws zone boxes over the inspected frame.
 *
 * The overlay is one SVG whose viewBox is the image's NATURAL pixel size, so
 * zone coordinates from the product file can be used verbatim — no scaling
 * maths, and it stays correct at every container width. Until an image loads
 * (or when there is none) it falls back to the product's reference resolution
 * so the zone map is still inspectable on an empty dataset.
 *
 * `focus` crops the view to the part of the frame worth looking at (a
 * product's view_box). It only applies while the frame is the size the zones
 * were drawn on. The height is capped so a tall portrait frame doesn't push
 * the rest of the console off screen.
 */
export function ZoneOverlay({
  src,
  zones,
  referenceSize,
  focus = null,
  maxHeightVh = 72,
  selectedZone,
  onSelectZone,
  emptyHint,
}: {
  src: string | null;
  zones: OverlayZone[];
  referenceSize: [number, number];
  focus?: Box | null;
  maxHeightVh?: number;
  selectedZone?: string | null;
  onSelectZone?: (zoneId: string) => void;
  emptyHint?: string;
}) {
  const imgRef = useRef<HTMLImageElement>(null);
  const [natural, setNatural] = useState<[number, number] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setNatural(null);
    setFailed(false);
  }, [src]);

  // A cached image can finish loading before React attaches onLoad.
  useEffect(() => {
    const img = imgRef.current;
    if (img?.complete && img.naturalWidth > 0) {
      setNatural([img.naturalWidth, img.naturalHeight]);
    }
  }, [src]);

  const [vw, vh] = natural ?? referenceSize;
  const view: Box =
    focus && vw === referenceSize[0] && vh === referenceSize[1] ? focus : { x: 0, y: 0, w: vw, h: vh };
  const span = Math.max(view.w, view.h);
  const labelSize = span * 0.02;
  const strokeWidth = span * 0.0022;
  const showImage = Boolean(src) && !failed;

  return (
    <div
      className="relative mx-auto overflow-hidden rounded-md border border-line bg-muted"
      style={{
        aspectRatio: `${view.w} / ${view.h}`,
        width: `min(100%, calc(${maxHeightVh}vh * ${view.w / view.h}))`,
      }}
    >
      {/* The whole frame, scaled and shifted so that `view` fills the box. */}
      <div
        className="absolute"
        style={{
          width: `${(vw / view.w) * 100}%`,
          height: `${(vh / view.h) * 100}%`,
          left: `${(-view.x / view.w) * 100}%`,
          top: `${(-view.y / view.h) * 100}%`,
        }}
      >
        {showImage ? (
          <img
            ref={imgRef}
            src={src ?? undefined}
            alt="Frame under inspection with detection zones marked"
            className="absolute inset-0 h-full w-full object-contain"
            onLoad={(event) => {
              const el = event.currentTarget;
              if (el.naturalWidth > 0) setNatural([el.naturalWidth, el.naturalHeight]);
            }}
            onError={() => setFailed(true)}
          />
        ) : null}

        <svg
          viewBox={`0 0 ${vw} ${vh}`}
          preserveAspectRatio="xMidYMid meet"
          className="absolute inset-0 h-full w-full"
          role="img"
          aria-label={`Zone map: ${zones.map((z) => `${z.id} ${z.status ?? "not inspected"}`).join(", ")}`}
        >
          {zones.map((zone) => {
            const colour = zone.color ?? STROKE[zone.status ?? "idle"];
            const selected = selectedZone === zone.id;
            const interactive = Boolean(onSelectZone);
            const boxStroke = selected ? strokeWidth * 2 : strokeWidth;
            const tag = zone.label ?? zone.id;
            const labelWidth = labelSize * (0.62 * tag.length + 0.7);
            const labelY = Math.max(0, zone.y - labelSize * 1.35);
            return (
              <g
                key={zone.id}
                className={interactive ? "cursor-pointer" : undefined}
                onClick={interactive ? () => onSelectZone?.(zone.id) : undefined}
                tabIndex={interactive ? 0 : undefined}
                role={interactive ? "button" : undefined}
                aria-label={interactive ? `Zone ${zone.id}${zone.caption ? `: ${zone.caption}` : ""}` : undefined}
                onKeyDown={
                  interactive
                    ? (event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onSelectZone?.(zone.id);
                        }
                      }
                    : undefined
                }
              >
                {/* Dark halo under the stroke, so the box shows on any background. */}
                <rect
                  x={zone.x}
                  y={zone.y}
                  width={zone.w}
                  height={zone.h}
                  fill="none"
                  stroke={HALO}
                  strokeWidth={boxStroke + strokeWidth * 1.6}
                  rx={strokeWidth}
                />
                <rect
                  x={zone.x}
                  y={zone.y}
                  width={zone.w}
                  height={zone.h}
                  fill={selected ? colour : "transparent"}
                  fillOpacity={selected ? 0.2 : 0}
                  stroke={colour}
                  strokeWidth={boxStroke}
                  strokeDasharray={zone.status ? undefined : `${strokeWidth * 4} ${strokeWidth * 3}`}
                  rx={strokeWidth}
                />
                <rect
                  x={zone.x}
                  y={labelY}
                  width={labelWidth}
                  height={labelSize * 1.35}
                  fill={colour}
                  stroke={HALO}
                  strokeWidth={strokeWidth * 0.8}
                  rx={strokeWidth}
                />
                <text
                  x={zone.x + labelSize * 0.35}
                  y={labelY + labelSize * 0.95}
                  fill={LABEL_TEXT}
                  fontSize={labelSize}
                  fontFamily="var(--font-mono, monospace)"
                  fontWeight={700}
                >
                  {tag}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {showImage ? null : (
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-2 text-muted-fg">
          <ImageOff className="h-6 w-6" aria-hidden />
          <p className="max-w-xs px-4 text-center text-xs leading-relaxed">
            {failed
              ? "That image could not be loaded."
              : (emptyHint ?? "No frame loaded — the boxes show where each zone sits.")}
          </p>
        </div>
      )}
    </div>
  );
}
