"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { LucideIcon } from "lucide-react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  CircleSlash,
  Crosshair,
  Frame,
  Loader2,
  Maximize,
  RotateCcw,
  Save,
  SkipForward,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import { MarkCanvas, viewAround, zoomView } from "@/components/MarkCanvas";
import { ProductPicker } from "@/components/ProductPicker";
import { ZoneCrop } from "@/components/ZoneCrop";
import { api, apiUrl } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type {
  Box,
  BoxTuple,
  MarkImage,
  MarkList,
  MarkRecord,
  MarkState,
  ProductDetail,
  ProductSummary,
  ZoneMark,
} from "@/lib/types";

const NUDGE: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

const STATE_OPTIONS: { state: MarkState; label: string; icon: LucideIcon; active: string }[] = [
  { state: "present", label: "There", icon: CheckCircle2, active: "border-pass-line bg-pass-bg text-pass" },
  { state: "missing", label: "Missing", icon: CircleSlash, active: "border-fail-line bg-fail-bg text-fail" },
  { state: "wrong", label: "Wrong part", icon: AlertTriangle, active: "border-warn-line bg-warn-bg text-warn" },
];

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

function sameSize(a: [number, number], b: [number, number]): boolean {
  return a[0] === b[0] && a[1] === b[1];
}

function clampBox([x, y, w, h]: number[], [width, height]: [number, number]): BoxTuple {
  const boxW = Math.max(1, Math.min(Math.round(w), width));
  const boxH = Math.max(1, Math.min(Math.round(h), height));
  return [
    Math.min(Math.max(0, Math.round(x)), width - boxW),
    Math.min(Math.max(0, Math.round(y)), height - boxH),
    boxW,
    boxH,
  ];
}

/** Every zone, boxed where the zone map puts it, scaled to this photo's size. */
function fromZoneMap(product: ProductDetail, size: [number, number]): ZoneMark[] {
  const [refW, refH] = product.reference_resolution;
  const sx = size[0] / refW;
  const sy = size[1] / refH;
  return product.zones.map((zone) => ({
    zone: zone.id,
    box: clampBox([zone.x * sx, zone.y * sy, zone.w * sx, zone.h * sy], size),
    state: "present",
  }));
}

/** Saved marks, with any zone added to the product since then filled in from the zone map. */
function fromRecord(product: ProductDetail, record: MarkRecord, size: [number, number]): ZoneMark[] {
  const saved = new Map(record.zones.map((mark) => [mark.zone, mark]));
  return fromZoneMap(product, size).map((fallback) => {
    const mark = saved.get(fallback.zone);
    return mark ? { ...mark, box: clampBox(mark.box, size) } : fallback;
  });
}

function initialView(product: ProductDetail, size: [number, number]): Box {
  return product.view_box && sameSize(size, product.reference_resolution)
    ? product.view_box
    : { x: 0, y: 0, w: size[0], h: size[1] };
}

function IconButton({
  label,
  icon: Icon,
  onClick,
  disabled,
}: {
  label: string;
  icon: LucideIcon;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      title={label}
      className="flex h-8 w-8 items-center justify-center rounded-md border border-line text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg disabled:opacity-40 disabled:hover:bg-transparent"
    >
      <Icon className="h-4 w-4" aria-hidden />
    </button>
  );
}

function PhotoChips({ entry }: { entry: MarkImage }) {
  const chip = "inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap";
  if (entry.error) {
    return (
      <span className={`${chip} border-fail-line bg-fail-bg text-fail`} title={entry.error}>
        Unreadable
      </span>
    );
  }
  if (!entry.marked) {
    return <span className={`${chip} border-line text-muted-fg`}>Not marked</span>;
  }
  if (entry.outdated) {
    return (
      <span className={`${chip} border-warn-line bg-warn-bg text-warn`} title="The product's zones changed after this photo was marked.">
        Re-mark
      </span>
    );
  }
  return (
    <>
      {entry.missing > 0 ? (
        <span className={`${chip} border-fail-line bg-fail-bg text-fail`}>{entry.missing} missing</span>
      ) : null}
      {entry.wrong > 0 ? (
        <span className={`${chip} border-warn-line bg-warn-bg text-warn`}>{entry.wrong} wrong</span>
      ) : null}
      <span className={`${chip} border-pass-line bg-pass-bg text-pass`}>
        <CheckCircle2 className="h-3 w-3" aria-hidden />
        Marked
      </span>
    </>
  );
}

/**
 * The Mark page — Step 7 of the plan. For each photo in data/images, every
 * zone of the product gets a box and a verdict: the part is there, missing,
 * or a different part. Boxes start from the product's zone map, so with a
 * fixed camera most of them only need a glance. The saved marks become the
 * detector's training labels.
 */
export function MarkView({
  products,
  productId,
  setProductId,
  productsError,
}: {
  products: ProductSummary[];
  productId: string | null;
  setProductId: (id: string) => void;
  productsError: string | null;
}) {
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [list, setList] = useState<MarkList | null>(null);
  const [image, setImage] = useState<string | null>(null);
  const [imageSize, setImageSize] = useState<[number, number] | null>(null);
  const [fileSize, setFileSize] = useState<[number, number] | null>(null);
  const [loadingImage, setLoadingImage] = useState(false);
  const [saved, setSaved] = useState<MarkRecord | null>(null);
  const [draft, setDraft] = useState<ZoneMark[] | null>(null);
  const [dirty, setDirty] = useState(false);
  const [selectedZone, setSelectedZone] = useState<string | null>(null);
  const [view, setView] = useState<Box | null>(null);
  const [busy, setBusy] = useState<"save" | "next" | "map" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // The product and its photo list; open on the first photo still to mark.
  useEffect(() => {
    if (!productId) return;
    let cancelled = false;
    setProduct(null);
    setList(null);
    setImage(null);
    (async () => {
      try {
        const [nextProduct, nextList] = await Promise.all([api.product(productId), api.marks(productId)]);
        if (cancelled) return;
        setProduct(nextProduct);
        setList(nextList);
        setImage((nextList.images.find((entry) => !entry.marked) ?? nextList.images[0])?.name ?? null);
      } catch (err) {
        if (!cancelled) setError(errorText(err, "Could not load the photos"));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [productId]);

  // One photo: its real pixel size (from the browser) and any saved marks.
  useEffect(() => {
    if (!productId || !image) return;
    let cancelled = false;
    setDraft(null);
    setSaved(null);
    setImageSize(null);
    setFileSize(null);
    setDirty(false);
    setSelectedZone(null);
    setLoadingImage(true);

    const photo = new window.Image();
    const loaded = new Promise<[number, number]>((resolve, reject) => {
      photo.onload = () => resolve([photo.naturalWidth, photo.naturalHeight]);
      photo.onerror = () => reject(new Error(`${image} could not be loaded.`));
    });
    photo.src = apiUrl(`/api/sources/${encodeURIComponent(image)}`);

    (async () => {
      try {
        const [size, response] = await Promise.all([loaded, api.mark(productId, image)]);
        if (cancelled) return;
        setImageSize(size);
        setFileSize(response.image_size);
        setSaved(response.record);
      } catch (err) {
        if (!cancelled) setError(errorText(err, "Could not open the photo"));
      } finally {
        if (!cancelled) setLoadingImage(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [productId, image]);

  // Boxes to edit, once both the product and the photo are in.
  useEffect(() => {
    if (!product || !imageSize || loadingImage || draft !== null) return;
    setDraft(saved ? fromRecord(product, saved, imageSize) : fromZoneMap(product, imageSize));
    setView(initialView(product, imageSize));
  }, [product, imageSize, loadingImage, saved, draft]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const componentsById = useMemo(
    () => new Map((product?.components ?? []).map((component) => [component.id, component])),
    [product],
  );
  const variants = useMemo(
    () => Array.from(new Set((product?.components ?? []).map((component) => component.variant))),
    [product],
  );

  const expectedFor = useCallback(
    (zoneId: string) => {
      const zone = product?.zones.find((candidate) => candidate.id === zoneId);
      return zone ? componentsById.get(zone.expected_component_id) : undefined;
    },
    [product, componentsById],
  );

  /** Parts that could be in a zone instead of the expected one, look-alikes (§14) first. */
  const alternativesFor = useCallback(
    (zoneId: string): string[] => {
      const expected = expectedFor(zoneId);
      if (!expected) return variants;
      const others = variants.filter((variant) => variant !== expected.variant);
      const sameKind = new Set(
        (product?.components ?? []).filter((c) => c.category === expected.category).map((c) => c.variant),
      );
      return [...others.filter((v) => sameKind.has(v)), ...others.filter((v) => !sameKind.has(v))];
    },
    [expectedFor, variants, product],
  );

  const confirmDiscard = () => !dirty || window.confirm(`Discard your unsaved marks on ${image}?`);

  const choosePhoto = (name: string) => {
    if (name === image || !confirmDiscard()) return;
    setNotice(null);
    setImage(name);
  };

  const changeBox = useCallback((zone: string, box: BoxTuple) => {
    setDraft((current) => current?.map((mark) => (mark.zone === zone ? { ...mark, box } : mark)) ?? current);
    setDirty(true);
  }, []);

  const setZoneState = (zone: string, state: MarkState, actual?: string) => {
    setDraft(
      (current) =>
        current?.map((mark) => {
          if (mark.zone !== zone) return mark;
          if (state !== "wrong") return { zone: mark.zone, box: mark.box, state };
          return { ...mark, state, actual: actual ?? mark.actual ?? alternativesFor(zone)[0] };
        }) ?? current,
    );
    setDirty(true);
  };

  const selectRow = (mark: ZoneMark) => {
    setSelectedZone(mark.zone);
    setView(viewAround(mark.box));
  };

  const sizeConflict = Boolean(fileSize && imageSize && !sameSize(fileSize, imageSize));
  const ready = Boolean(product && image && imageSize && draft && view);

  const save = async (then: "stay" | "next") => {
    if (!productId || !image || !imageSize || !draft || busy || sizeConflict) return;
    setBusy(then === "next" ? "next" : "save");
    setError(null);
    setNotice(null);
    try {
      const record = await api.saveMark(productId, image, { image_size: imageSize, zones: draft });
      setSaved(record);
      setDirty(false);
      const nextList = await api.marks(productId);
      setList(nextList);
      if (then === "next") {
        const at = nextList.images.findIndex((entry) => entry.name === image);
        const following =
          nextList.images.slice(at + 1).find((entry) => !entry.marked) ??
          nextList.images.find((entry) => !entry.marked);
        if (following) setImage(following.name);
        else setNotice("Saved. Every photo is marked.");
      } else {
        setNotice(`Saved ${image}.`);
      }
    } catch (err) {
      setError(errorText(err, "Could not save the marks"));
    } finally {
      setBusy(null);
    }
  };

  const saveRef = useRef(save);
  useEffect(() => {
    saveRef.current = save;
  });

  const useAsZoneMap = async () => {
    if (!product || !image || !imageSize || !draft || busy || sizeConflict) return;
    const confirmed = window.confirm(
      `Make these ${draft.length} boxes the zone map for ${product.id} · ${product.name}?\n\n` +
        "New photos will start with their boxes here, and the Console will check these positions. " +
        "The current map is kept in config/products/previous.",
    );
    if (!confirmed) return;
    setBusy("map");
    setError(null);
    setNotice(null);
    try {
      const updated = await api.setZoneMap(product.id, { image, image_size: imageSize, zones: draft });
      setProduct(updated);
      setNotice(`${product.id}'s zone map now comes from ${image}.`);
    } catch (err) {
      setError(errorText(err, "Could not update the zone map"));
    } finally {
      setBusy(null);
    }
  };

  // Arrow keys nudge the selected box (Shift for 10 px); Ctrl+S saves.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, select, textarea")) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault();
        void saveRef.current("stay");
        return;
      }
      const nudge = NUDGE[event.key];
      if (!nudge || !selectedZone || !imageSize) return;
      event.preventDefault();
      const step = event.shiftKey ? 10 : 1;
      setDraft(
        (current) =>
          current?.map((mark) =>
            mark.zone === selectedZone
              ? {
                  ...mark,
                  box: clampBox(
                    [mark.box[0] + nudge[0] * step, mark.box[1] + nudge[1] * step, mark.box[2], mark.box[3]],
                    imageSize,
                  ),
                }
              : mark,
          ) ?? current,
      );
      setDirty(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedZone, imageSize]);

  const zoomBy = (factor: number) => {
    if (!view || !imageSize) return;
    setView(zoomView(view, factor, view.x + view.w / 2, view.y + view.h / 2, imageSize));
  };

  const counts = useMemo(() => {
    const tally: Record<MarkState, number> = { present: 0, missing: 0, wrong: 0 };
    for (const mark of draft ?? []) tally[mark.state] += 1;
    return tally;
  }, [draft]);

  const markedCount = list?.images.filter((entry) => entry.marked).length ?? 0;
  const imageUrl = image ? apiUrl(`/api/sources/${encodeURIComponent(image)}`) : null;
  const selectedMark = draft?.find((mark) => mark.zone === selectedZone) ?? null;
  const stretched =
    !saved && product && imageSize && !sameSize(imageSize, product.reference_resolution)
      ? `The zone map was drawn on a ${product.reference_resolution[0]} × ${product.reference_resolution[1]} photo and this one is ${imageSize[0]} × ${imageSize[1]}, so the boxes are only scaled to fit. Fit them to the parts, then use them as the zone map.`
      : null;
  const shownError =
    error ??
    productsError ??
    (sizeConflict && fileSize && imageSize
      ? `The file says ${image} is ${fileSize[0]} × ${fileSize[1]}, but the browser shows it as ${imageSize[0]} × ${imageSize[1]} (probably rotation metadata), so boxes drawn here would land in the wrong place. Saving is off for this photo.`
      : null);

  return (
    <div className="flex flex-col gap-3">
      {shownError ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-fail-line bg-fail-bg px-3 py-2 text-sm text-fail"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <p className="leading-snug">{shownError}</p>
          {error ? (
            <button
              type="button"
              onClick={() => setError(null)}
              className="ml-auto shrink-0 text-xs underline underline-offset-2"
            >
              Dismiss
            </button>
          ) : null}
        </div>
      ) : null}
      {notice ? (
        <div
          role="status"
          className="flex items-start gap-2 rounded-md border border-pass-line bg-pass-bg px-3 py-2 text-sm text-pass"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <p className="leading-snug">{notice}</p>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="ml-auto shrink-0 text-xs underline underline-offset-2"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
        {/* Photos */}
        <div className="flex flex-col gap-3 lg:col-span-3">
          <section className="card p-3" aria-label="Product">
            <ProductPicker
              id="mark-product"
              products={products}
              value={productId}
              onChange={(id) => {
                if (id && id !== productId && confirmDiscard()) setProductId(id);
              }}
            />
            {product && list ? (
              <p className="mt-2 text-[11px] leading-relaxed text-muted-fg">
                {product.zone_count} zones per photo · {list.classes.length} part types for the detector to learn
              </p>
            ) : null}
          </section>

          <section className="card flex flex-col" aria-labelledby="photos-heading">
            <div className="flex items-baseline gap-2 border-b border-line px-3 py-2">
              <h2 id="photos-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Photos
              </h2>
              {list ? (
                <span className="tnum ml-auto text-[11px] text-muted-fg">
                  {markedCount} of {list.images.length} marked
                </span>
              ) : null}
            </div>
            {list && list.images.length > 0 ? (
              <div
                className="h-1 bg-muted"
                role="progressbar"
                aria-label="Photos marked"
                aria-valuemin={0}
                aria-valuemax={list.images.length}
                aria-valuenow={markedCount}
              >
                <div className="h-full bg-pass transition-[width] duration-300" style={{ width: `${(markedCount / list.images.length) * 100}%` }} />
              </div>
            ) : null}
            <div className="max-h-[440px] overflow-y-auto scrollbar-thin">
              {list === null ? (
                <p className="px-3 py-4 text-xs text-muted-fg">Loading…</p>
              ) : list.images.length === 0 ? (
                <p className="px-3 py-4 text-xs leading-relaxed text-muted-fg">
                  No photos in <span className="font-mono">data/images</span> yet. Take them with{" "}
                  <span className="font-mono">capture/capture_images.py</span>.
                </p>
              ) : (
                <ul>
                  {list.images.map((entry) => {
                    const active = entry.name === image;
                    return (
                      <li key={entry.name}>
                        <button
                          type="button"
                          onClick={() => choosePhoto(entry.name)}
                          aria-pressed={active}
                          className={`flex w-full items-center gap-1.5 border-b border-line/60 px-3 py-2 text-left transition-colors duration-150 ${
                            active ? "bg-muted" : "hover:bg-muted/60"
                          }`}
                        >
                          <span className="min-w-0 flex-1 truncate font-mono text-xs">{entry.name}</span>
                          <PhotoChips entry={entry} />
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </section>
        </div>

        {/* Photo */}
        <div className="lg:col-span-6">
          <section className="card p-3" aria-labelledby="photo-heading">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <h2 id="photo-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Photo
              </h2>
              <span className="min-w-0 truncate font-mono text-[11px] text-muted-fg">{image ?? "—"}</span>
              {dirty ? (
                <span className="rounded border border-warn-line bg-warn-bg px-1.5 py-0.5 text-[11px] font-medium text-warn">
                  Unsaved
                </span>
              ) : null}
              <div className="ml-auto flex items-center gap-1">
                <IconButton label="Zoom in" icon={ZoomIn} onClick={() => zoomBy(1 / 1.4)} disabled={!ready} />
                <IconButton label="Zoom out" icon={ZoomOut} onClick={() => zoomBy(1.4)} disabled={!ready} />
                <IconButton
                  label="Show the whole photo"
                  icon={Maximize}
                  onClick={() => imageSize && setView({ x: 0, y: 0, w: imageSize[0], h: imageSize[1] })}
                  disabled={!ready}
                />
                <IconButton
                  label="Zoom to the selected zone"
                  icon={Crosshair}
                  onClick={() => selectedMark && setView(viewAround(selectedMark.box))}
                  disabled={!ready || !selectedMark}
                />
              </div>
            </div>

            <div className="relative h-[62vh] min-h-[320px] overflow-hidden rounded-md border border-line bg-muted">
              {ready && imageUrl && imageSize && draft && view ? (
                <MarkCanvas
                  src={imageUrl}
                  imageSize={imageSize}
                  marks={draft}
                  selectedZone={selectedZone}
                  onSelectZone={setSelectedZone}
                  onChangeBox={changeBox}
                  view={view}
                  onViewChange={setView}
                />
              ) : (
                <div className="absolute inset-0 flex items-center justify-center gap-2 text-xs text-muted-fg">
                  {loadingImage ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
                  {loadingImage ? "Opening the photo…" : image ? "" : "Pick a photo to mark."}
                </div>
              )}
            </div>

            <p className="mt-2 text-[11px] leading-relaxed text-muted-fg">
              Drag a box to move it, and the corners of the selected box to resize it. Scroll to zoom and drag the
              photo to pan. Arrow keys nudge the selected box (Shift for 10 px); Ctrl+S saves.
            </p>
            {stretched ? <p className="mt-1 text-[11px] leading-relaxed text-warn">{stretched}</p> : null}
          </section>
        </div>

        {/* Save + zone map */}
        <div className="flex flex-col gap-3 lg:col-span-3">
          <section className="card p-3" aria-labelledby="save-heading">
            <h2 id="save-heading" className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-fg">
              This photo
            </h2>
            <dl className="mb-3 grid grid-cols-3 gap-1.5 text-center">
              {STATE_OPTIONS.map((option) => (
                <div key={option.state} className={`rounded border px-1 py-1.5 ${counts[option.state] ? option.active : "border-line text-muted-fg"}`}>
                  <dt className="text-[11px] font-medium">{option.label}</dt>
                  <dd className="tnum text-lg font-semibold leading-tight">{counts[option.state]}</dd>
                </div>
              ))}
            </dl>

            <button
              type="button"
              onClick={() => void save("next")}
              disabled={!ready || Boolean(busy) || sizeConflict}
              className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-accent-fg transition-colors duration-200 hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === "next" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <SkipForward className="h-4 w-4" aria-hidden />}
              Save &amp; next photo
            </button>
            <button
              type="button"
              onClick={() => void save("stay")}
              disabled={!ready || Boolean(busy) || sizeConflict}
              className="mt-2 flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-md border border-line px-2 text-xs font-medium text-fg transition-colors duration-200 hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === "save" ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> : <Save className="h-3.5 w-3.5" aria-hidden />}
              Save
            </button>
            <p className="mt-2 text-[11px] leading-relaxed text-muted-fg">
              {saved ? `Saved ${formatDateTime(saved.updated)}.` : "Not saved yet. The boxes start from the zone map."}
            </p>

            <div className="mt-3 flex flex-col gap-1.5 border-t border-line pt-3">
              {dirty && saved && product && imageSize ? (
                <button
                  type="button"
                  onClick={() => {
                    setDraft(fromRecord(product, saved, imageSize));
                    setDirty(false);
                  }}
                  className="flex min-h-[32px] items-center gap-1.5 rounded-md px-2 text-xs font-medium text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg"
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden />
                  Undo changes since the last save
                </button>
              ) : null}
              <button
                type="button"
                onClick={() => {
                  if (!product || !imageSize) return;
                  setDraft(fromZoneMap(product, imageSize));
                  setDirty(true);
                }}
                disabled={!ready}
                className="flex min-h-[32px] items-center gap-1.5 rounded-md px-2 text-xs font-medium text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg disabled:opacity-40"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden />
                Start again from the zone map
              </button>
            </div>
          </section>

          <section className="card p-3" aria-labelledby="map-heading">
            <h2 id="map-heading" className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-fg">
              Zone map
            </h2>
            <p className="mb-2 text-[11px] leading-relaxed text-muted-fg">
              On the first photo from the fixed camera, fit every box to its part and make them the zone map. Every
              later photo then opens with its boxes already in place.
            </p>
            <button
              type="button"
              onClick={() => void useAsZoneMap()}
              disabled={!ready || Boolean(busy) || sizeConflict}
              className="flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-md border border-line px-2 text-xs font-medium text-fg transition-colors duration-200 hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === "map" ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> : <Frame className="h-3.5 w-3.5" aria-hidden />}
              Use these boxes as the zone map
            </button>
            {product ? (
              <p className="mt-2 font-mono text-[11px] text-muted-fg">
                Now from {product.reference_image?.name ?? "—"} · {product.reference_resolution[0]} ×{" "}
                {product.reference_resolution[1]}
              </p>
            ) : null}
          </section>
        </div>
      </div>

      {/* Zones */}
      <section className="card" aria-labelledby="zones-heading">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 border-b border-line px-3 py-2">
          <h2 id="zones-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
            Zones
          </h2>
          <span className="text-[11px] text-muted-fg">
            Click a row to zoom to its box, then say what is really in it.
          </span>
        </div>

        {draft && product ? (
          <div className="overflow-x-auto scrollbar-thin">
            <table className="w-full min-w-[680px] border-collapse text-sm">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-muted-fg">
                  <th scope="col" className="px-2 py-2 font-medium">
                    Zone
                  </th>
                  <th scope="col" className="px-2 py-2 font-medium">
                    Expected part
                  </th>
                  <th scope="col" className="px-2 py-2 font-medium">
                    What is there
                  </th>
                </tr>
              </thead>
              <tbody>
                {draft.map((mark) => {
                  const zone = product.zones.find((candidate) => candidate.id === mark.zone);
                  const expected = expectedFor(mark.zone);
                  const selected = mark.zone === selectedZone;
                  return (
                    <tr
                      key={mark.zone}
                      onClick={() => selectRow(mark)}
                      className={`cursor-pointer border-b border-line/70 transition-colors duration-150 ${
                        selected ? "bg-muted" : "hover:bg-muted/60"
                      }`}
                    >
                      <th scope="row" className="px-2 py-1.5 text-left font-normal">
                        <div className="flex items-center gap-2">
                          {imageUrl ? (
                            <ZoneCrop
                              src={imageUrl}
                              box={{ x: mark.box[0], y: mark.box[1], w: mark.box[2], h: mark.box[3] }}
                              className="h-10 w-10 shrink-0"
                            />
                          ) : null}
                          <div className="leading-tight">
                            <div className="font-mono text-xs font-semibold">{mark.zone}</div>
                            {zone?.location ? <div className="text-[11px] text-muted-fg">{zone.location}</div> : null}
                          </div>
                        </div>
                      </th>
                      <td className="px-2 py-1.5">
                        <div className="leading-tight">{expected?.name ?? "—"}</div>
                        <div className="font-mono text-[11px] text-muted-fg">
                          {expected ? `${expected.variant} · ${expected.category}` : ""}
                        </div>
                      </td>
                      <td className="px-2 py-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <div role="radiogroup" aria-label={`What is in zone ${mark.zone}`} className="flex gap-1">
                            {STATE_OPTIONS.map((option) => {
                              const Icon = option.icon;
                              const active = mark.state === option.state;
                              return (
                                <button
                                  key={option.state}
                                  type="button"
                                  role="radio"
                                  aria-checked={active}
                                  onClick={(event) => {
                                    event.stopPropagation();
                                    setSelectedZone(mark.zone);
                                    setZoneState(mark.zone, option.state);
                                  }}
                                  className={`flex min-h-[32px] items-center gap-1 rounded border px-2 text-xs font-medium transition-colors duration-150 ${
                                    active ? option.active : "border-line text-muted-fg hover:bg-muted hover:text-fg"
                                  }`}
                                >
                                  <Icon className="h-3.5 w-3.5" aria-hidden />
                                  {option.label}
                                </button>
                              );
                            })}
                          </div>
                          {mark.state === "wrong" ? (
                            <select
                              aria-label={`Part really in zone ${mark.zone}`}
                              value={mark.actual ?? ""}
                              onClick={(event) => event.stopPropagation()}
                              onChange={(event) => setZoneState(mark.zone, "wrong", event.target.value)}
                              className="min-h-[32px] cursor-pointer rounded-md border border-line bg-card px-2 font-mono text-xs text-fg"
                            >
                              {alternativesFor(mark.zone).map((variant) => (
                                <option key={variant} value={variant}>
                                  {variant}
                                </option>
                              ))}
                            </select>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="px-3 py-6 text-center text-xs text-muted-fg">{image ? "Opening the photo…" : "No photo open."}</p>
        )}
      </section>
    </div>
  );
}
