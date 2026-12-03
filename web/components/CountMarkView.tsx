"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { LucideIcon } from "lucide-react";
import {
  AlertCircle,
  CheckCircle2,
  Hand,
  Loader2,
  Maximize,
  Save,
  SkipForward,
  Sparkles,
  SquareDashedMousePointer,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import { MarkCanvas, viewAround, zoomView } from "@/components/MarkCanvas";
import { ProductPicker } from "@/components/ProductPicker";
import { api, apiUrl } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type {
  Box,
  BoxTuple,
  CountMark,
  CountMarkRecord,
  MarkImage,
  MarkList,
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

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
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

function IconButton({
  label,
  icon: Icon,
  onClick,
  disabled,
  active,
}: {
  label: string;
  icon: LucideIcon;
  onClick: () => void;
  disabled?: boolean;
  active?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      aria-pressed={active}
      title={label}
      className={`flex h-8 w-8 items-center justify-center rounded-md border transition-colors duration-200 disabled:opacity-40 ${
        active ? "border-accent bg-muted text-fg" : "border-line text-muted-fg hover:bg-muted hover:text-fg"
      }`}
    >
      <Icon className="h-4 w-4" aria-hidden />
    </button>
  );
}

function PhotoChips({ entry, expected }: { entry: MarkImage; expected: number }) {
  const chip = "inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap";
  if (entry.error) {
    return (
      <span className={`${chip} border-fail-line bg-fail-bg text-fail`} title={entry.error}>
        Unreadable
      </span>
    );
  }
  if (!entry.marked) return <span className={`${chip} border-line text-muted-fg`}>Not marked</span>;
  if (entry.outdated) {
    return (
      <span className={`${chip} border-warn-line bg-warn-bg text-warn`} title="Marked before this product was checked by count.">
        Re-mark
      </span>
    );
  }
  return (
    <>
      <span className={`${chip} border-line text-muted-fg`}>
        {entry.boxes ?? 0}/{expected}
      </span>
      {entry.missing > 0 ? (
        <span className={`${chip} border-fail-line bg-fail-bg text-fail`}>{entry.missing} missing</span>
      ) : (
        <span className={`${chip} border-pass-line bg-pass-bg text-pass`}>
          <CheckCircle2 className="h-3 w-3" aria-hidden />
          Marked
        </span>
      )}
    </>
  );
}

/**
 * The Mark page for a count product (config/products, "mode": "count"). There are no zones:
 * the operator draws a box round every part that is visible and names it. A missing part
 * simply gets no box, so a photo with a screw taken out is marked with three boxes. The saved
 * boxes become the detector's training labels (api/marks.py, yolo_lines).
 */
export function CountMarkView({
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
  const [saved, setSaved] = useState<CountMarkRecord | null>(null);
  const [boxes, setBoxes] = useState<CountMark[] | null>(null);
  const [dirty, setDirty] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const [view, setView] = useState<Box | null>(null);
  const [drawing, setDrawing] = useState(true);
  const [label, setLabel] = useState<string | null>(null);
  const [busy, setBusy] = useState<"save" | "next" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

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
        setLabel(nextList.classes[0] ?? null);
        setImage((nextList.images.find((entry) => !entry.marked) ?? nextList.images[0])?.name ?? null);
      } catch (err) {
        if (!cancelled) setError(errorText(err, "Could not load the photos"));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [productId]);

  useEffect(() => {
    if (!productId || !image) return;
    let cancelled = false;
    setBoxes(null);
    setSaved(null);
    setImageSize(null);
    setFileSize(null);
    setDirty(false);
    setSelected(null);

    const photo = new window.Image();
    const loaded = new Promise<[number, number]>((resolve, reject) => {
      photo.onload = () => resolve([photo.naturalWidth, photo.naturalHeight]);
      photo.onerror = () => reject(new Error(`${image} could not be loaded.`));
    });
    photo.src = apiUrl(`/api/sources/${encodeURIComponent(image)}`);

    (async () => {
      try {
        const [size, response] = await Promise.all([loaded, api.countMark(productId, image)]);
        if (cancelled) return;
        const record = response.record?.mode === "count" ? response.record : null;
        setImageSize(size);
        setFileSize(response.image_size);
        setSaved(record);
        setBoxes((record?.boxes ?? []).map((mark) => ({ ...mark, box: clampBox(mark.box, size) })));
        setView({ x: 0, y: 0, w: size[0], h: size[1] });
      } catch (err) {
        if (!cancelled) setError(errorText(err, "Could not open the photo"));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [productId, image]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const expected = list?.expected_per_class ?? {};
  const expectedTotal = Object.values(expected).reduce((sum, n) => sum + n, 0);
  const classes = list?.classes ?? [];

  const tally = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const mark of boxes ?? []) counts[mark.label] = (counts[mark.label] ?? 0) + 1;
    return counts;
  }, [boxes]);

  // MarkCanvas edits zone marks; a count box is shown as one with its number as the id.
  const canvasMarks: ZoneMark[] = useMemo(
    () => (boxes ?? []).map((mark, index) => ({ zone: String(index + 1), box: mark.box, state: "present" })),
    [boxes],
  );

  const confirmDiscard = () => !dirty || window.confirm(`Discard your unsaved boxes on ${image}?`);

  const choosePhoto = (name: string) => {
    if (name === image || !confirmDiscard()) return;
    setNotice(null);
    setImage(name);
  };

  const changeBox = useCallback((zone: string, box: BoxTuple) => {
    const index = Number(zone) - 1;
    setBoxes((current) => current?.map((mark, i) => (i === index ? { ...mark, box } : mark)) ?? current);
    setDirty(true);
  }, []);

  const addBox = useCallback(
    (box: BoxTuple) => {
      if (!label) return;
      setBoxes((current) => {
        const next = [...(current ?? []), { box, label }];
        setSelected(next.length - 1);
        return next;
      });
      setDirty(true);
    },
    [label],
  );

  const removeBox = useCallback((index: number) => {
    setBoxes((current) => current?.filter((_, i) => i !== index) ?? current);
    setSelected(null);
    setDirty(true);
  }, []);

  const [suggesting, setSuggesting] = useState(false);

  // Start from the boxes the product's own model finds; they stay unsaved until the user saves.
  const suggest = async () => {
    if (!productId || !image || !imageSize || suggesting) return;
    const count = boxes?.length ?? 0;
    if (count > 0 && !window.confirm(`Replace your ${count} ${count === 1 ? "box" : "boxes"} with the model's suggestions?`)) return;
    setSuggesting(true);
    setError(null);
    setNotice(null);
    try {
      const result = await api.suggestCountMarks(productId, image);
      setBoxes(result.boxes.map(({ box, label: name }) => ({ box: clampBox(box, imageSize), label: name })));
      setSelected(null);
      setDirty(true);
      setNotice(
        result.boxes.length
          ? `${result.model} suggested ${result.boxes.length} ${result.boxes.length === 1 ? "box" : "boxes"}. Check each one: fix the box or its part name, delete wrong ones, add any it missed, then save.`
          : `${result.model} found nothing here. Box the parts by hand.`,
      );
    } catch (err) {
      setError(errorText(err, "Could not suggest boxes"));
    } finally {
      setSuggesting(false);
    }
  };

  const sizeConflict = Boolean(
    fileSize && imageSize && (fileSize[0] !== imageSize[0] || fileSize[1] !== imageSize[1]),
  );
  const ready = Boolean(product && image && imageSize && boxes && view);

  const save = async (then: "stay" | "next") => {
    if (!productId || !image || !imageSize || !boxes || busy || sizeConflict) return;
    setBusy(then === "next" ? "next" : "save");
    setError(null);
    setNotice(null);
    try {
      const record = await api.saveCountMark(productId, image, { image_size: imageSize, boxes });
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
        setNotice(`Saved ${image}: ${boxes.length} ${boxes.length === 1 ? "box" : "boxes"}.`);
      }
    } catch (err) {
      setError(errorText(err, "Could not save the boxes"));
    } finally {
      setBusy(null);
    }
  };

  const saveRef = useRef(save);
  useEffect(() => {
    saveRef.current = save;
  });

  // Ctrl+S saves · Delete removes the selected box · arrows nudge it (Shift for 10 px) · D/P switch tools.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, select, textarea")) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault();
        void saveRef.current("stay");
        return;
      }
      if (event.key === "d" || event.key === "D") setDrawing(true);
      if (event.key === "p" || event.key === "P") setDrawing(false);
      if (selected === null || !imageSize) return;
      if (event.key === "Delete" || event.key === "Backspace") {
        event.preventDefault();
        removeBox(selected);
        return;
      }
      const nudge = NUDGE[event.key];
      if (!nudge) return;
      event.preventDefault();
      const step = event.shiftKey ? 10 : 1;
      setBoxes(
        (current) =>
          current?.map((mark, i) =>
            i === selected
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
  }, [selected, imageSize, removeBox]);

  const zoomBy = (factor: number) => {
    if (!view || !imageSize) return;
    setView(zoomView(view, factor, view.x + view.w / 2, view.y + view.h / 2, imageSize));
  };

  const markedCount = list?.images.filter((entry) => entry.marked).length ?? 0;
  const imageUrl = image ? apiUrl(`/api/sources/${encodeURIComponent(image)}`) : null;
  const shownError =
    error ??
    productsError ??
    (sizeConflict && fileSize && imageSize
      ? `The file says ${image} is ${fileSize[0]} × ${fileSize[1]}, but the browser shows it as ${imageSize[0]} × ${imageSize[1]} (probably rotation metadata), so boxes drawn here would land in the wrong place. Saving is off for this photo.`
      : null);

  return (
    <div className="flex flex-col gap-3">
      {shownError ? (
        <div role="alert" className="flex items-start gap-2 rounded-md border border-fail-line bg-fail-bg px-3 py-2 text-sm text-fail">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <p className="leading-snug">{shownError}</p>
          {error ? (
            <button type="button" onClick={() => setError(null)} className="ml-auto shrink-0 text-xs underline underline-offset-2">
              Dismiss
            </button>
          ) : null}
        </div>
      ) : null}
      {notice ? (
        <div role="status" className="flex items-start gap-2 rounded-md border border-pass-line bg-pass-bg px-3 py-2 text-sm text-pass">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <p className="leading-snug">{notice}</p>
          <button type="button" onClick={() => setNotice(null)} className="ml-auto shrink-0 text-xs underline underline-offset-2">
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
            {product ? (
              <p className="mt-2 text-[11px] leading-relaxed text-muted-fg">
                Checked by count · box every visible{" "}
                {Object.entries(expected)
                  .map(([name, n]) => `${name} (${n} on a complete part)`)
                  .join(", ")}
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
            <div className="max-h-[440px] overflow-y-auto scrollbar-thin">
              {list === null ? (
                <p className="px-3 py-4 text-xs text-muted-fg">Loading…</p>
              ) : list.images.length === 0 ? (
                <p className="px-3 py-4 text-xs leading-relaxed text-muted-fg">
                  No photos in <span className="font-mono">data/images</span> yet. Upload them on the Console, or copy
                  them into that folder.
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
                          <PhotoChips entry={entry} expected={expectedTotal} />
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
                <IconButton
                  label={suggesting ? "Suggesting boxes…" : "Suggest boxes with this product's model"}
                  icon={suggesting ? Loader2 : Sparkles}
                  onClick={() => void suggest()}
                  disabled={!ready || suggesting || sizeConflict}
                />
                <IconButton label="Draw boxes (D)" icon={SquareDashedMousePointer} onClick={() => setDrawing(true)} active={drawing} disabled={!ready} />
                <IconButton label="Pan the photo (P)" icon={Hand} onClick={() => setDrawing(false)} active={!drawing} disabled={!ready} />
                <IconButton label="Zoom in" icon={ZoomIn} onClick={() => zoomBy(1 / 1.4)} disabled={!ready} />
                <IconButton label="Zoom out" icon={ZoomOut} onClick={() => zoomBy(1.4)} disabled={!ready} />
                <IconButton
                  label="Show the whole photo"
                  icon={Maximize}
                  onClick={() => imageSize && setView({ x: 0, y: 0, w: imageSize[0], h: imageSize[1] })}
                  disabled={!ready}
                />
              </div>
            </div>

            <div className="relative h-[62vh] min-h-[320px] overflow-hidden rounded-md border border-line bg-muted">
              {ready && imageUrl && imageSize && view ? (
                <MarkCanvas
                  src={imageUrl}
                  imageSize={imageSize}
                  marks={canvasMarks}
                  selectedZone={selected === null ? null : String(selected + 1)}
                  onSelectZone={(zone) => setSelected(Number(zone) - 1)}
                  onChangeBox={changeBox}
                  view={view}
                  onViewChange={setView}
                  drawing={drawing}
                  onDrawBox={addBox}
                  labelOf={(mark) => {
                    const box = boxes?.[Number(mark.zone) - 1];
                    return classes.length > 1 && box ? `${mark.zone} ${box.label}` : mark.zone;
                  }}
                />
              ) : (
                <div className="flex h-full items-center justify-center gap-2 text-sm text-muted-fg">
                  {image ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
                  {image ? "Loading the photo…" : "No photo selected"}
                </div>
              )}
            </div>
            <p className="mt-2 text-[11px] leading-relaxed text-muted-fg">
              Drag on the photo to box a part · drag a box to move it · drag its corners to resize · scroll to zoom ·{" "}
              <kbd className="font-mono">Del</kbd> removes the selected box · <kbd className="font-mono">Ctrl+S</kbd> saves
            </p>
          </section>
        </div>

        {/* Boxes */}
        <div className="flex flex-col gap-3 lg:col-span-3">
          <section className="card p-3" aria-labelledby="count-heading">
            <h2 id="count-heading" className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-fg">
              Count on this photo
            </h2>
            {Object.entries(expected).map(([name, n]) => {
              const have = tally[name] ?? 0;
              return (
                <p key={name} className="flex items-baseline gap-2 text-sm">
                  <span className="font-mono">{name}</span>
                  <span className={`tnum ml-auto font-mono font-semibold ${have === n ? "text-pass" : have < n ? "text-fail" : "text-warn"}`}>
                    {have} / {n}
                  </span>
                </p>
              );
            })}
            <p className="mt-2 text-[11px] leading-relaxed text-muted-fg">
              Box only what you can see. A part that has been taken out gets no box — that is how the detector learns
              what a missing one looks like.
            </p>
            {classes.length > 1 ? (
              <label className="mt-3 block text-xs font-medium">
                New boxes are
                <select
                  value={label ?? ""}
                  onChange={(event) => setLabel(event.target.value)}
                  className="mt-1 block w-full rounded-md border border-line bg-card px-2 py-1.5 font-mono text-xs"
                >
                  {classes.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
          </section>

          <section className="card flex flex-col" aria-labelledby="boxes-heading">
            <div className="border-b border-line px-3 py-2">
              <h2 id="boxes-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Boxes
              </h2>
            </div>
            {boxes && boxes.length > 0 ? (
              <ul className="max-h-[260px] overflow-y-auto scrollbar-thin">
                {boxes.map((mark, index) => (
                  <li
                    key={`${index}-${mark.box.join(",")}`}
                    className={`flex items-center gap-2 border-b border-line/60 px-3 py-1.5 text-xs ${selected === index ? "bg-muted" : ""}`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setSelected(index);
                        setView(viewAround(mark.box));
                      }}
                      className="flex min-w-0 flex-1 items-baseline gap-2 text-left"
                    >
                      <span className="font-mono font-semibold">{index + 1}</span>
                      <span className="font-mono">{mark.label}</span>
                      <span className="tnum ml-auto font-mono text-[11px] text-muted-fg">
                        {mark.box[2]}×{mark.box[3]}
                      </span>
                    </button>
                    {classes.length > 1 ? (
                      <select
                        aria-label={`Box ${index + 1} part`}
                        value={mark.label}
                        onChange={(event) => {
                          const next = event.target.value;
                          setBoxes((current) => current?.map((m, i) => (i === index ? { ...m, label: next } : m)) ?? current);
                          setDirty(true);
                        }}
                        className="rounded border border-line bg-card px-1 py-0.5 font-mono text-[11px]"
                      >
                        {classes.map((name) => (
                          <option key={name} value={name}>
                            {name}
                          </option>
                        ))}
                      </select>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => removeBox(index)}
                      aria-label={`Remove box ${index + 1}`}
                      title="Remove this box"
                      className="flex h-6 w-6 items-center justify-center rounded text-muted-fg hover:bg-fail-bg hover:text-fail"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-3 py-4 text-xs leading-relaxed text-muted-fg">
                {ready ? "No boxes yet. Drag on the photo round each visible part." : "—"}
              </p>
            )}
          </section>

          <section className="card flex flex-col gap-2 p-3" aria-label="Save">
            <button
              type="button"
              onClick={() => void save("next")}
              disabled={!ready || Boolean(busy) || sizeConflict}
              className="flex min-h-[44px] items-center justify-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-accent-fg transition-colors duration-200 hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === "next" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <SkipForward className="h-4 w-4" aria-hidden />}
              Save &amp; next
            </button>
            <button
              type="button"
              onClick={() => void save("stay")}
              disabled={!ready || Boolean(busy) || sizeConflict}
              className="flex min-h-[36px] items-center justify-center gap-2 rounded-md border border-line px-3 text-xs font-medium transition-colors duration-200 hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy === "save" ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> : <Save className="h-3.5 w-3.5" aria-hidden />}
              Save
            </button>
            {saved ? (
              <p className="text-[11px] text-muted-fg">Last saved {formatDateTime(saved.updated)}</p>
            ) : null}
          </section>
        </div>
      </div>
    </div>
  );
}
