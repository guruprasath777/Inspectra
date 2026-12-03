"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, Aperture, CheckCircle2, Loader2, Play, RefreshCw } from "lucide-react";

import { CountTable, type CountRow } from "@/components/CountTable";
import { ProductPicker } from "@/components/ProductPicker";
import { SourcePanel, type SourceMode } from "@/components/SourcePanel";
import { VerdictPanel } from "@/components/VerdictPanel";
import { ZoneOverlay, type OverlayZone } from "@/components/ZoneOverlay";
import { ZoneTable, type ZoneRow } from "@/components/ZoneTable";
import { api, apiUrl } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { CameraInfo, Health, InspectionRecord, ProductDetail, SourceEntry } from "@/lib/types";
import { useProducts } from "@/lib/useProducts";

type FrameKind = "live" | "inspected" | "selected" | "reference" | "none";

export function Console() {
  const { products, productId, setProductId, error: productsError } = useProducts();
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [sources, setSources] = useState<SourceEntry[]>([]);
  const [mode, setMode] = useState<SourceMode>("simulate");
  const [selectedSource, setSelectedSource] = useState<string | null>(null);
  const [record, setRecord] = useState<InspectionRecord | null>(null);
  const [selectedZone, setSelectedZone] = useState<string | null>(null);
  const [confidence, setConfidence] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [streamKey, setStreamKey] = useState(0);
  const [trainingShot, setTrainingShot] = useState<{ name: string; count: number } | null>(null);
  const [cameras, setCameras] = useState<CameraInfo[] | null>(null);
  const [camerasLoading, setCamerasLoading] = useState(false);
  const [cameraIndex, setCameraIndex] = useState<number | null>(null);

  const refreshCameras = useCallback(async () => {
    setCamerasLoading(true);
    try {
      const { cameras: found, current } = await api.cameras();
      setCameras(found);
      setCameraIndex((index) => index ?? current);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not list the cameras");
    } finally {
      setCamerasLoading(false);
    }
  }, []);

  // The camera list is only needed for live mode, and probing opens each device, so wait for it.
  useEffect(() => {
    if (mode === "live" && cameras === null && !camerasLoading) void refreshCameras();
  }, [mode, cameras, camerasLoading, refreshCameras]);

  const refreshSources = useCallback(async () => {
    try {
      const { sources: next } = await api.sources();
      setSources(next);
      setSelectedSource((current) => current ?? next[0]?.name ?? null);
    } catch {
      /* the health pill already reports an unreachable API */
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const nextHealth = await api.health();
        if (cancelled) return;
        setHealth(nextHealth);
        // Default to whatever the environment can actually do.
        if (nextHealth.capabilities.can_read_images && nextHealth.image_count > 0) {
          setMode("stored");
        } else if (nextHealth.capabilities.can_read_images) {
          setMode("live");
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not reach the API");
      }
    })();
    void refreshSources();
    return () => {
      cancelled = true;
    };
  }, [refreshSources]);

  // The checklist, the zone boxes and the thresholds all belong to the selected product.
  useEffect(() => {
    if (!productId) return;
    let cancelled = false;
    setProduct(null);
    setRecord(null);
    setSelectedZone(null);
    (async () => {
      try {
        const next = await api.product(productId);
        if (cancelled) return;
        setProduct(next);
        setConfidence((current) => current ?? next.settings.confidence_threshold);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load the product");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [productId]);

  const run = useCallback(async () => {
    if (!productId) return;
    setBusy(true);
    setError(null);
    try {
      let next: InspectionRecord;
      if (mode === "live") {
        const result = await api.capture({
          product_id: productId,
          label: "capture",
          index: cameraIndex ?? health?.camera.index,
        });
        if (!result.record) throw new Error("Capture succeeded but no inspection came back.");
        next = result.record;
        void refreshSources();
      } else if (mode === "stored") {
        if (!selectedSource) throw new Error("Pick an image first.");
        next = await api.inspect({
          product_id: productId,
          source_name: selectedSource,
          confidence: confidence ?? undefined,
        });
      } else {
        next = await api.inspect({ product_id: productId, simulate: true });
      }
      setRecord(next);
      setSelectedZone(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Inspection failed");
    } finally {
      setBusy(false);
    }
  }, [productId, mode, selectedSource, confidence, refreshSources, cameraIndex, health]);

  // Training photos: save the frame as <product>_NNNN.jpg, no inspection, no verdict.
  const captureForTraining = useCallback(async () => {
    if (!productId) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.capture({
        product_id: productId,
        label: productId.toLowerCase(),
        index: cameraIndex ?? health?.camera.index,
        inspect: false,
        numbered: true,
      });
      setTrainingShot({ name: result.name, count: result.count });
      void refreshSources();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Capture failed");
    } finally {
      setBusy(false);
    }
  }, [productId, cameraIndex, health, refreshSources]);

  // Space takes a training photo in live mode, so the operator can keep both hands on the part.
  useEffect(() => {
    if (mode !== "live") return;
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (event.code !== "Space" || target?.closest("input, select, textarea, button")) return;
      event.preventDefault();
      if (!busy) void captureForTraining();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mode, busy, captureForTraining]);

  const upload = useCallback(
    async (file: File) => {
      if (!productId) return;
      setBusy(true);
      setError(null);
      try {
        const next = await api.upload(file, productId);
        setRecord(next);
        setSelectedZone(null);
        if (next.source.name) setSelectedSource(next.source.name);
        void refreshSources();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Upload failed");
      } finally {
        setBusy(false);
      }
    },
    [productId, refreshSources],
  );

  const activeCamera = cameraIndex ?? health?.camera.index ?? 0;
  const liveStreamUrl =
    mode === "live" && health?.capabilities.can_read_images
      ? apiUrl(`/api/camera/stream?index=${activeCamera}&t=${streamKey}`)
      : null;
  const referenceUrl = product?.reference_image?.url ? apiUrl(product.reference_image.url) : null;

  // What the frame shows, in priority order. The product's reference photo is
  // the fallback, so its checklist is visible on the real part before any run.
  const frame = useMemo<{ url: string | null; kind: FrameKind }>(() => {
    if (liveStreamUrl) return { url: liveStreamUrl, kind: "live" };
    if (record?.source.url) return { url: apiUrl(record.source.url), kind: "inspected" };
    if (mode === "stored" && selectedSource) return { url: apiUrl(`/api/sources/${selectedSource}`), kind: "selected" };
    if (referenceUrl) return { url: referenceUrl, kind: "reference" };
    return { url: null, kind: "none" };
  }, [liveStreamUrl, record, mode, selectedSource, referenceUrl]);

  // Zone boxes come from the last result when there is one, so the overlay
  // shows verdict colours; otherwise from the product, so the map is still visible.
  const overlayZones: OverlayZone[] = useMemo(() => {
    // A count product has no zones: draw what the detector found instead, numbered, and
    // coloured by whether each box was confident enough to be counted.
    if (record?.mode === "count") {
      if (liveStreamUrl) return [];
      return (record.detections ?? []).map((detection, index) => {
        const counted = detection.confidence >= record.min_accept_confidence;
        return {
          id: String(index + 1),
          ...detection.box,
          status: counted ? "PASS" : "LOW_CONFIDENCE",
          caption: `${detection.class_name} ${Math.round(detection.confidence * 100)}%${counted ? "" : " — not counted"}`,
        };
      });
    }
    if (record && !liveStreamUrl) {
      return record.zones
        .filter((zone) => zone.box)
        .map((zone) => ({
          id: zone.zone_id,
          ...zone.box!,
          status: zone.status,
          caption: `${zone.expected_component_name} — ${zone.status}`,
        }));
    }
    return (product?.zones ?? []).map((zone) => ({
      id: zone.id,
      x: zone.x,
      y: zone.y,
      w: zone.w,
      h: zone.h,
      caption: zone.location,
    }));
  }, [record, product, liveStreamUrl]);

  const counted = product?.mode === "count";

  // A count product's checklist: what to count, and the counts once inspected.
  const countRows: CountRow[] = useMemo(() => {
    if (record?.mode === "count" && record.counts) {
      return record.counts.map((count) => ({ ...count }));
    }
    return (product?.counts ?? []).map((count) => ({
      label: count.variant,
      name: count.name,
      location: count.location,
      expected: count.expected,
      found: null,
      doubtful: null,
      status: null,
    }));
  }, [record, product]);

  // Before the first run the table is the product's checklist, waiting to be filled in.
  const rows: ZoneRow[] = useMemo(() => {
    if (record) return record.zones;
    if (!product) return [];
    const componentsById = new Map(product.components.map((component) => [component.id, component]));
    return product.zones.map((zone) => {
      const component = componentsById.get(zone.expected_component_id);
      return {
        zone_id: zone.id,
        location: zone.location,
        expected_component_id: zone.expected_component_id,
        expected_component_name: component?.name ?? zone.expected_component_id,
        expected_category: component?.category ?? "",
        expected_variant: component?.variant,
        detected_class: null,
        confidence: null,
        status: null,
        box: { x: zone.x, y: zone.y, w: zone.w, h: zone.h },
      };
    });
  }, [record, product]);

  const referenceSize: [number, number] = product?.reference_resolution ?? [1920, 1080];
  const runLabel = mode === "live" ? "Capture & inspect" : mode === "stored" ? "Inspect image" : "Run simulation";
  const frameCaption =
    frame.kind === "reference"
      ? record?.simulated
        ? "reference photo · simulated detections"
        : "reference photo · not inspected"
      : (record?.source.name ?? (mode === "stored" ? selectedSource : null) ?? "—");
  const shownError = error ?? productsError;

  return (
    <div className="flex flex-col gap-3">
      {shownError ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-fail-line bg-fail-bg px-3 py-2 text-sm text-fail"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <p className="leading-snug">{shownError}</p>
          <button
            type="button"
            onClick={() => setError(null)}
            className="ml-auto shrink-0 text-xs underline underline-offset-2"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
        {/* Controls */}
        <div className="flex flex-col gap-3 lg:col-span-3">
          <section className="card p-3" aria-label="Product">
            <ProductPicker
              id="console-product"
              products={products}
              value={productId}
              onChange={(id) => {
                if (id) setProductId(id);
              }}
            />
            {product ? (
              <p className="mt-2 text-[11px] leading-relaxed text-muted-fg">
                {product.mode === "count"
                  ? `Counts ${product.counts.map((count) => `${count.expected} × ${count.name.toLowerCase()}`).join(", ")} · any pose`
                  : `${product.zone_count} zones · ${
                      product.match_on === "variant" ? "the exact part must match" : "only the part type must match"
                    }`}
                {" · "}
                <Link href="/products" className="underline underline-offset-2 hover:text-fg">
                  view checklist
                </Link>
              </p>
            ) : null}
          </section>

          <SourcePanel
            mode={mode}
            onModeChange={(next) => {
              setMode(next);
              setError(null);
              setRecord(null);
              setSelectedZone(null);
            }}
            health={health}
            sources={sources}
            selectedSource={selectedSource}
            onSelectSource={setSelectedSource}
            onUpload={upload}
            busy={busy}
            cameras={cameras}
            camerasLoading={camerasLoading}
            cameraIndex={activeCamera}
            onCameraChange={(index) => {
              setCameraIndex(index);
              setRecord(null);
              setError(null);
            }}
            onRefreshCameras={() => void refreshCameras()}
          />

          <section className="card p-3" aria-labelledby="run-heading">
            <h2 id="run-heading" className="sr-only">
              Run inspection
            </h2>

            {mode === "stored" && confidence !== null ? (
              <div className="mb-3">
                <label
                  htmlFor="confidence"
                  className="mb-1 flex items-baseline justify-between text-xs font-medium"
                >
                  <span>Detection threshold</span>
                  <span className="tnum text-muted-fg">{Math.round(confidence * 100)}%</span>
                </label>
                <input
                  id="confidence"
                  type="range"
                  min={0.05}
                  max={0.95}
                  step={0.05}
                  value={confidence}
                  onChange={(event) => setConfidence(Number(event.target.value))}
                  className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-muted accent-[var(--accent)]"
                />
                <p className="mt-1 text-[11px] leading-snug text-muted-fg">
                  Boxes below this score are discarded before the verdict runs.
                </p>
              </div>
            ) : null}

            <button
              type="button"
              onClick={run}
              disabled={busy || !product || (mode === "stored" && !selectedSource)}
              className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-accent-fg transition-colors duration-200 hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
              ) : (
                <Play className="h-4 w-4" aria-hidden />
              )}
              {busy ? "Inspecting…" : runLabel}
            </button>

            {mode === "live" ? (
              <div className="mt-2 rounded-md border border-line p-2">
                <button
                  type="button"
                  onClick={() => void captureForTraining()}
                  disabled={busy || !product}
                  className="flex min-h-[40px] w-full items-center justify-center gap-2 rounded-md border border-accent px-3 text-sm font-semibold text-fg transition-colors duration-200 hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Aperture className="h-4 w-4" aria-hidden />
                  Capture for training
                </button>
                <p className="mt-1.5 text-[11px] leading-snug text-muted-fg">
                  Saves the frame as{" "}
                  <span className="font-mono">{(productId ?? "p").toLowerCase()}_0001.jpg</span>, … with no
                  inspection. Press <kbd className="font-mono">Space</kbd> to take one.
                </p>
                {trainingShot ? (
                  <p className="mt-1.5 flex items-center gap-1.5 text-[11px] font-medium text-pass" role="status">
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden />
                    Saved <span className="font-mono">{trainingShot.name}</span> ·{" "}
                    <span className="tnum">{trainingShot.count}</span> training photos
                  </p>
                ) : null}
              </div>
            ) : null}

            {mode === "live" ? (
              <button
                type="button"
                onClick={() => setStreamKey((key) => key + 1)}
                className="mt-2 flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-md border border-line px-2 text-xs font-medium text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                Reconnect stream
              </button>
            ) : null}
          </section>
        </div>

        {/* Frame */}
        <div className="lg:col-span-6">
          <section className="card p-3" aria-labelledby="frame-heading">
            <div className="mb-2 flex items-baseline gap-2">
              <h2 id="frame-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Frame
              </h2>
              {liveStreamUrl ? (
                <span className="flex items-center gap-1.5 text-[11px] font-medium text-fail">
                  <span className="live-dot h-1.5 w-1.5 rounded-full bg-fail" aria-hidden />
                  LIVE
                </span>
              ) : null}
              <span className="ml-auto truncate font-mono text-[11px] text-muted-fg">{frameCaption}</span>
            </div>

            <ZoneOverlay
              src={frame.url}
              zones={overlayZones}
              referenceSize={referenceSize}
              focus={product?.view_box ?? null}
              selectedZone={selectedZone}
              onSelectZone={(zoneId) => setSelectedZone((current) => (current === zoneId ? null : zoneId))}
              emptyHint={
                product
                  ? counted
                    ? "No frame for this product yet — upload or pick a photo of it."
                    : "No frame for this product yet — the dashed boxes are its zones."
                  : "Loading the product…"
              }
            />

            {record ? (
              <p className="mt-2 text-[11px] text-muted-fg">
                {formatDateTime(record.timestamp)} · threshold{" "}
                <span className="tnum">{Math.round(record.confidence_threshold * 100)}%</span> · accept{" "}
                <span className="tnum">{Math.round(record.min_accept_confidence * 100)}%</span>
                {record.weights ? (
                  <>
                    {" · "}
                    <span className="font-mono">{record.weights}</span>
                  </>
                ) : null}
              </p>
            ) : null}
          </section>
        </div>

        {/* Verdict */}
        <div className="lg:col-span-3">
          <VerdictPanel record={record} />
        </div>
      </div>

      {/* Checklist */}
      <section className="card" aria-labelledby="zones-heading">
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 border-b border-line px-3 py-2">
          <h2 id="zones-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
            Checklist
          </h2>
          <span className="text-[11px] text-muted-fg">
            {record
              ? counted
                ? "The numbered boxes on the frame are what the detector found"
                : "Click a row to highlight it on the frame"
              : product
                ? `What ${product.name} is checked for — run an inspection to fill in the results`
                : "Loading the product…"}
          </span>
        </div>

        {counted ? (
          <CountTable rows={countRows} />
        ) : rows.length > 0 ? (
          <ZoneTable
            zones={rows}
            sourceUrl={frame.kind === "live" ? null : frame.url}
            minAcceptConfidence={record?.min_accept_confidence ?? product?.settings.min_accept_confidence ?? 0.5}
            selectedZone={selectedZone}
            onSelectZone={(zoneId) => setSelectedZone((current) => (current === zoneId ? null : zoneId))}
          />
        ) : (
          <p className="px-3 py-6 text-center text-xs text-muted-fg">
            {product ? "This product has no zones." : "Loading…"}
          </p>
        )}
      </section>
    </div>
  );
}
