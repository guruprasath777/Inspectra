"use client";

import { useEffect, useRef, useState } from "react";

import type { Box, BoxTuple, MarkState, ZoneMark } from "@/lib/types";

/*
 * Fixed colours, not theme tokens, for the same reason as ZoneOverlay: the
 * boxes sit on a photo, so they need bright strokes over a dark halo. The
 * hues match the status badges (pass / missing / wrong part).
 */
const STROKE: Record<MarkState, string> = {
  present: "#34d399",
  missing: "#f87171",
  wrong: "#fbbf24",
};
const HALO = "rgba(15, 23, 42, 0.65)";
const LABEL_TEXT = "#0f172a";
const MIN_BOX = 6;
const MIN_SPAN = 60;
/** Screen pixels a pointer must travel before a press on a box becomes a drag. */
const DRAG_SLOP = 4;

type Corner = "nw" | "ne" | "sw" | "se";
const CORNERS: Corner[] = ["nw", "ne", "sw", "se"];

interface DragBase {
  pointerId: number;
  /** Screen → photo pixels, frozen at the press so panning doesn't feed back into itself. */
  inverse: DOMMatrix;
  origin: DOMPoint;
  client: [number, number];
  active: boolean;
}
type Drag =
  | (DragBase & { kind: "pan"; view: Box })
  | (DragBase & { kind: "draw" })
  | (DragBase & { kind: "move" | Corner; zone: string; box: BoxTuple });

/** The box spanned by two photo points, clamped to the photo. */
function spanned(a: DOMPoint, b: { x: number; y: number }, [width, height]: [number, number]): BoxTuple {
  const left = Math.max(0, Math.min(a.x, b.x));
  const top = Math.max(0, Math.min(a.y, b.y));
  const right = Math.min(width, Math.max(a.x, b.x));
  const bottom = Math.min(height, Math.max(a.y, b.y));
  const x = Math.round(left);
  const y = Math.round(top);
  return [x, y, Math.max(0, Math.round(right) - x), Math.max(0, Math.round(bottom) - y)];
}

/** Zoom `view` by `factor` around the photo point (cx, cy). */
export function zoomView(view: Box, factor: number, cx: number, cy: number, size: [number, number]): Box {
  const span = Math.max(view.w, view.h);
  const maxSpan = Math.max(size[0], size[1]) * 1.25;
  const scale = Math.min(Math.max(factor, MIN_SPAN / span), maxSpan / span);
  return { x: cx - (cx - view.x) * scale, y: cy - (cy - view.y) * scale, w: view.w * scale, h: view.h * scale };
}

/** A square view around one box, with room to judge the part in context. */
export function viewAround(box: BoxTuple): Box {
  const [x, y, w, h] = box;
  const span = Math.max(w, h, MIN_SPAN) * 3;
  return { x: x + w / 2 - span / 2, y: y + h / 2 - span / 2, w: span, h: span };
}

function moved(box: BoxTuple, dx: number, dy: number, [width, height]: [number, number]): BoxTuple {
  const [x, y, w, h] = box;
  return [
    Math.round(Math.min(Math.max(0, x + dx), width - w)),
    Math.round(Math.min(Math.max(0, y + dy), height - h)),
    w,
    h,
  ];
}

function resized(box: BoxTuple, corner: Corner, dx: number, dy: number, [width, height]: [number, number]): BoxTuple {
  let left = box[0];
  let top = box[1];
  let right = box[0] + box[2];
  let bottom = box[1] + box[3];
  if (corner === "nw" || corner === "sw") left = Math.max(0, Math.min(left + dx, right - MIN_BOX));
  if (corner === "ne" || corner === "se") right = Math.min(width, Math.max(right + dx, left + MIN_BOX));
  if (corner === "nw" || corner === "ne") top = Math.max(0, Math.min(top + dy, bottom - MIN_BOX));
  if (corner === "sw" || corner === "se") bottom = Math.min(height, Math.max(bottom + dy, top + MIN_BOX));
  const x = Math.round(left);
  const y = Math.round(top);
  return [x, y, Math.round(right) - x, Math.round(bottom) - y];
}

/**
 * The photo with one editable box per zone.
 *
 * Everything lives in one SVG whose viewBox is `view`, in photo pixels, so the
 * boxes need no scaling maths. Screen points are mapped back with the SVG's own
 * transform. Drag a box to move it, drag the selected box's corners to resize,
 * scroll to zoom and drag the photo to pan. With `onDrawBox` and `drawing`, dragging
 * on the photo draws a new box instead of panning (count products' free boxes).
 */
export function MarkCanvas({
  src,
  imageSize,
  marks,
  selectedZone,
  onSelectZone,
  onChangeBox,
  view,
  onViewChange,
  drawing = false,
  onDrawBox,
  labelOf,
}: {
  src: string;
  imageSize: [number, number];
  marks: ZoneMark[];
  selectedZone: string | null;
  onSelectZone: (zone: string) => void;
  onChangeBox: (zone: string, box: BoxTuple) => void;
  view: Box;
  onViewChange: (view: Box) => void;
  /** When true (and onDrawBox is given), dragging on the photo draws a box instead of panning. */
  drawing?: boolean;
  onDrawBox?: (box: BoxTuple) => void;
  /** The text on a box's tag; the zone id by default. */
  labelOf?: (mark: ZoneMark) => string;
}) {
  const [preview, setPreview] = useState<BoxTuple | null>(null);
  const canDraw = drawing && Boolean(onDrawBox);
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<Drag | null>(null);
  const viewRef = useRef(view);
  const changeView = useRef(onViewChange);
  useEffect(() => {
    viewRef.current = view;
    changeView.current = onViewChange;
  });

  // Wheel zoom needs a non-passive listener, or the page scrolls as well.
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (event: WheelEvent) => {
      const ctm = svg.getScreenCTM();
      if (!ctm) return;
      event.preventDefault();
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(ctm.inverse());
      changeView.current(zoomView(viewRef.current, event.deltaY < 0 ? 1 / 1.2 : 1.2, point.x, point.y, imageSize));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [imageSize]);

  const press = (event: React.PointerEvent, start: (base: DragBase) => Drag) => {
    const svg = svgRef.current;
    const ctm = svg?.getScreenCTM();
    if (!svg || !ctm || event.button !== 0) return;
    event.stopPropagation();
    const inverse = ctm.inverse();
    drag.current = start({
      pointerId: event.pointerId,
      inverse,
      origin: new DOMPoint(event.clientX, event.clientY).matrixTransform(inverse),
      client: [event.clientX, event.clientY],
      active: false,
    });
    svg.setPointerCapture(event.pointerId);
  };

  const pressBox = (event: React.PointerEvent, mark: ZoneMark, kind: "move" | Corner) => {
    onSelectZone(mark.zone);
    press(event, (base) => ({ ...base, kind, zone: mark.zone, box: mark.box }));
  };

  const onPointerMove = (event: React.PointerEvent<SVGSVGElement>) => {
    const current = drag.current;
    if (!current || current.pointerId !== event.pointerId) return;
    if (!current.active) {
      const travelled = Math.hypot(event.clientX - current.client[0], event.clientY - current.client[1]);
      if (travelled < DRAG_SLOP) return;
      current.active = true;
    }
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(current.inverse);
    const dx = point.x - current.origin.x;
    const dy = point.y - current.origin.y;
    if (current.kind === "pan") {
      onViewChange({ ...current.view, x: current.view.x - dx, y: current.view.y - dy });
    } else if (current.kind === "draw") {
      setPreview(spanned(current.origin, point, imageSize));
    } else if (current.kind === "move") {
      onChangeBox(current.zone, moved(current.box, dx, dy, imageSize));
    } else {
      onChangeBox(current.zone, resized(current.box, current.kind as Corner, dx, dy, imageSize));
    }
  };

  const onPointerEnd = (event: React.PointerEvent<SVGSVGElement>) => {
    const current = drag.current;
    if (current?.pointerId !== event.pointerId) return;
    drag.current = null;
    if (current.kind === "draw") {
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(current.inverse);
      const box = spanned(current.origin, point, imageSize);
      setPreview(null);
      if (current.active && box[2] >= MIN_BOX && box[3] >= MIN_BOX) onDrawBox?.(box);
    }
  };

  const [width, height] = imageSize;
  const span = Math.max(view.w, view.h);
  const stroke = span * 0.0028;
  const handle = span * 0.016;
  const labelSize = span * 0.018;

  // Big boxes first, so a small zone inside a big one can still be grabbed; the selected one on top.
  const ordered = [...marks].sort((a, b) => {
    if (a.zone === selectedZone) return 1;
    if (b.zone === selectedZone) return -1;
    return b.box[2] * b.box[3] - a.box[2] * a.box[3];
  });

  return (
    <svg
      ref={svgRef}
      viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
      preserveAspectRatio="xMidYMid meet"
      className={`h-full w-full touch-none select-none ${
        canDraw ? "cursor-crosshair" : "cursor-grab active:cursor-grabbing"
      }`}
      onPointerDown={(event) =>
        press(event, (base) => (canDraw ? { ...base, kind: "draw" } : { ...base, kind: "pan", view: viewRef.current }))
      }
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
      onPointerCancel={onPointerEnd}
      role="img"
      aria-label={`Photo with ${marks.length} zone boxes. Drag a box to move it, drag the corners of the selected box to resize it, scroll to zoom and drag the photo to pan.`}
    >
      <image href={src} x={0} y={0} width={width} height={height} preserveAspectRatio="none" />
      {ordered.map((mark) => {
        const [x, y, w, h] = mark.box;
        const colour = STROKE[mark.state];
        const selected = mark.zone === selectedZone;
        const tag = labelOf ? labelOf(mark) : mark.zone;
        const labelWidth = labelSize * (0.62 * tag.length + 0.7);
        const labelHeight = labelSize * 1.35;
        const labelY = y - labelHeight < view.y ? y : y - labelHeight;
        return (
          <g key={mark.zone}>
            <rect
              x={x}
              y={y}
              width={w}
              height={h}
              fill="none"
              stroke={HALO}
              strokeWidth={stroke * (selected ? 3.6 : 2.6)}
              pointerEvents="none"
            />
            <rect
              x={x}
              y={y}
              width={w}
              height={h}
              fill={colour}
              fillOpacity={selected ? 0.16 : 0}
              stroke={colour}
              strokeWidth={stroke * (selected ? 2 : 1)}
              strokeDasharray={mark.state === "missing" ? `${stroke * 4} ${stroke * 3}` : undefined}
              className="cursor-move"
              onPointerDown={(event) => pressBox(event, mark, "move")}
            />
            <g pointerEvents="none">
              <rect x={x} y={labelY} width={labelWidth} height={labelHeight} fill={colour} stroke={HALO} strokeWidth={stroke * 0.8} />
              <text
                x={x + labelSize * 0.35}
                y={labelY + labelSize * 0.95}
                fill={LABEL_TEXT}
                fontSize={labelSize}
                fontFamily="var(--font-mono, monospace)"
                fontWeight={700}
              >
                {tag}
              </text>
            </g>
            {selected
              ? CORNERS.map((corner) => {
                  const cx = corner.endsWith("w") ? x : x + w;
                  const cy = corner.startsWith("n") ? y : y + h;
                  return (
                    <rect
                      key={corner}
                      x={cx - handle / 2}
                      y={cy - handle / 2}
                      width={handle}
                      height={handle}
                      fill="#ffffff"
                      stroke={HALO}
                      strokeWidth={stroke}
                      className={corner === "nw" || corner === "se" ? "cursor-nwse-resize" : "cursor-nesw-resize"}
                      onPointerDown={(event) => pressBox(event, mark, corner)}
                    />
                  );
                })
              : null}
          </g>
        );
      })}
      {preview ? (
        <rect
          x={preview[0]}
          y={preview[1]}
          width={preview[2]}
          height={preview[3]}
          fill={STROKE.present}
          fillOpacity={0.12}
          stroke={STROKE.present}
          strokeWidth={stroke}
          strokeDasharray={`${stroke * 4} ${stroke * 3}`}
          pointerEvents="none"
        />
      ) : null}
    </svg>
  );
}
