"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, Camera, Images, Loader2, Pause, Play, RefreshCw, ScanSearch, Upload } from "lucide-react";

import { ZoneOverlay, type OverlayZone } from "@/components/ZoneOverlay";
import { api, apiUrl } from "@/lib/api";
import { formatDateTime, formatTime } from "@/lib/format";
import type { CameraInfo, IdentifyLogEntry, IdentifyModel, IdentifyResult, SourceEntry } from "@/lib/types";

const LOG_SHOWN = 100;

function sourceText(source: IdentifyLogEntry["source"]): string {
  if (source.kind === "camera") return `Camera ${source.index}`;
  return source.kind === "upload" ? `Upload · ${source.name}` : source.name;
}

/** Today's entries show the time only; older ones the date too. */
function whenText(iso: string): string {
  const date = new Date(iso);
  return date.toDateString() === new Date().toDateString() ? formatTime(iso) : formatDateTime(iso);
}

type Source = "camera" | "upload" | "stored";

const SOURCES: { id: Source; label: string; icon: typeof Camera }[] = [
  { id: "camera", label: "Camera", icon: Camera },
  { id: "upload", label: "Upload", icon: Upload },
  { id: "stored", label: "Stored", icon: Images },
];

/*
 * One colour per class, fixed for the session, so the same part keeps the same colour from frame
 * to frame. Bright hues that read over a photo, like the overlay's status colours.
 */
const PALETTE = ["#34d399", "#60a5fa", "#fbbf24", "#f472b6", "#a78bfa", "#f87171", "#2dd4bf", "#fb923c", "#a3e635"];

function colourFor(classes: string[], name: string): string {
  const index = classes.indexOf(name);
  return PALETTE[(index < 0 ? classes.length : index) % PALETTE.length];
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

type Display = "summary" | "boxes";
const DISPLAY_KEY = "inspectra.identify.display";

/** "hex_nut" -> "hex nut", and "hex nuts" when there is more than one. */
export function partName(className: string, count: number): string {
  const name = className.replace(/_/g, " ").trim();
  return count === 1 ? name : `${name}s`;
}

/** {"nut": 1, "bolt": 2} -> "1 nut and 2 bolts found"; nothing -> "No parts found". */
export function foundSentence(counts: Record<string, number>): string {
  const parts = Object.entries(counts)
    .filter(([, n]) => n > 0)
    .map(([name, n]) => `${n} ${partName(name, n)}`);
  if (parts.length === 0) return "No parts found";
  const list = parts.length === 1 ? parts[0] : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
  return `${list} found`;
}

/**
 * The Identify tab: hold any part in front of the camera (or upload a photo) and a trained model
 * names what it sees — "hex_nut 87%". No product, no verdict, nothing saved or added to history.
 */
export function IdentifyView() {
  const [models, setModels] = useState<IdentifyModel[] | null>(null);
  const [model, setModel] = useState<string | null>(null);
  const [source, setSource] = useState<Source>("camera");
  const [cameras, setCameras] = useState<CameraInfo[] | null>(null);
  const [cameraIndex, setCameraIndex] = useState<number>(0);
  const [stored, setStored] = useState<SourceEntry[]>([]);
  const [storedName, setStoredName] = useState<string | null>(null);
  const [uploadUrl, setUploadUrl] = useState<string | null>(null);
  const [confidence, setConfidence] = useState(0.35);
  const [result, setResult] = useState<IdentifyResult | null>(null);
  const [auto, setAuto] = useState(false);
  const [streamKey, setStreamKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Summary (the default) says what was found in words; Boxes draws every detection on the frame.
  const [display, setDisplay] = useState<Display>("summary");
  // The audit log: every result the server has logged, newest first.
  const [log, setLog] = useState<IdentifyLogEntry[] | null>(null);
  const [logTotal, setLogTotal] = useState(0);
  const [logError, setLogError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const autoRef = useRef(auto);

  useEffect(() => {
    autoRef.current = auto;
  }, [auto]);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(DISPLAY_KEY);
      if (saved === "summary" || saved === "boxes") setDisplay(saved);
    } catch {
      /* storage blocked: keep the default */
    }
  }, []);

  const loadLog = useCallback(async () => {
    try {
      const { entries, total } = await api.identifyLog(LOG_SHOWN);
      setLog(entries);
      setLogTotal(total);
      setLogError(null);
    } catch (err) {
      setLogError(errorText(err, "Could not load the log"));
    }
  }, []);

  useEffect(() => {
    void loadLog();
  }, [loadLog]);

  const chooseDisplay = (next: Display) => {
    setDisplay(next);
    try {
      window.localStorage.setItem(DISPLAY_KEY, next);
    } catch {
      /* storage blocked: the choice lasts for this visit only */
    }
  };

  useEffect(() => {
    (async () => {
      try {
        const { models: found } = await api.identifyModels();
        setModels(found);
        // Prefer the loose-fastener model trained on your own photos (f01.pt), then the general one.
        const preferred = ["f01.pt", "fasteners_merged.pt"];
        setModel(
          (preferred.map((name) => found.find((m) => m.name === name)).find(Boolean) ??
            found.find((m) => m.name.startsWith("fasteners")) ??
            found.find((m) => !/^p\d+\.pt$/i.test(m.name)) ??
            found[0])?.name ?? null,
        );
      } catch (err) {
        setError(errorText(err, "Could not list the models"));
      }
    })();
    (async () => {
      try {
        const { sources } = await api.sources();
        setStored(sources);
        setStoredName(sources[0]?.name ?? null);
      } catch {
        /* the models call reports an unreachable API */
      }
    })();
  }, []);

  const loadCameras = useCallback(async () => {
    try {
      const { cameras: found, current } = await api.cameras();
      setCameras(found);
      setCameraIndex((index) => (found.some((cam) => cam.index === index) ? index : current));
    } catch (err) {
      setError(errorText(err, "Could not list the cameras"));
    }
  }, []);

  useEffect(() => {
    if (source === "camera" && cameras === null) void loadCameras();
  }, [source, cameras, loadCameras]);

  const run = useCallback(
    async (file?: File) => {
      if (!model) return;
      setBusy(true);
      setError(null);
      try {
        let next: IdentifyResult;
        if (source === "camera") {
          next = await api.identify({ model, camera_index: cameraIndex, confidence, auto: autoRef.current });
        } else if (source === "stored") {
          if (!storedName) throw new Error("Pick a photo first.");
          next = await api.identify({ model, source_name: storedName, confidence });
        } else {
          const chosen = file ?? fileInput.current?.files?.[0];
          if (!chosen) throw new Error("Choose a photo to upload.");
          next = await api.identifyUpload(chosen, model, confidence);
        }
        setResult(next);
        const entry = next.log_entry;
        if (entry) {
          setLog((current) => [entry, ...(current ?? [])].slice(0, LOG_SHOWN));
          setLogTotal((n) => n + 1);
        }
      } catch (err) {
        setError(errorText(err, "Could not identify"));
        setAuto(false);
      } finally {
        setBusy(false);
      }
    },
    [model, source, cameraIndex, storedName, confidence],
  );

  // Auto: identify the camera frame again as soon as the last answer arrives (about once a second).
  useEffect(() => {
    if (!auto || source !== "camera" || busy) return;
    const timer = window.setTimeout(() => {
      if (autoRef.current) void run();
    }, 250);
    return () => window.clearTimeout(timer);
  }, [auto, source, busy, run, result]);

  // Camera: the live feed is always shown, and the latest answer is drawn over it. Identify reads
  // its own frame from the same camera, so the boxes are at most a second behind the picture.
  const frameUrl =
    source === "camera"
      ? apiUrl(`/api/camera/stream?index=${cameraIndex}&t=${streamKey}`)
      : source === "stored"
        ? storedName
          ? apiUrl(`/api/sources/${encodeURIComponent(storedName)}`)
          : null
        : uploadUrl;

  const classes = result?.classes ?? [];
  const zones: OverlayZone[] = useMemo(
    () =>
      (result?.detections ?? []).map((d, index) => ({
        id: String(index + 1),
        ...d.box,
        label: `${d.class_name} ${Math.round(d.confidence * 100)}%`,
        caption: d.class_name,
        color: colourFor(classes, d.class_name),
      })),
    [result, classes],
  );

  const noModels = models !== null && models.length === 0;
  const summary = display === "summary";
  const sentence = result ? foundSentence(result.counts) : null;

  return (
    <div className="flex flex-col gap-3">
      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-md border border-fail-line bg-fail-bg px-3 py-2 text-sm text-fail">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
          <p className="leading-snug">{error}</p>
          <button type="button" onClick={() => setError(null)} className="ml-auto shrink-0 text-xs underline underline-offset-2">
            Dismiss
          </button>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
        {/* Controls */}
        <div className="flex flex-col gap-3 lg:col-span-3">
          <section className="card p-3" aria-labelledby="identify-model-heading">
            <h2 id="identify-model-heading" className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-fg">
              Model
            </h2>
            {models === null ? (
              <p className="text-xs text-muted-fg">Loading…</p>
            ) : noModels ? (
              <p className="text-xs leading-relaxed text-muted-fg">
                No trained models in <span className="font-mono">models/</span> yet. Train one with{" "}
                <span className="font-mono">training/train_public.py</span> or{" "}
                <span className="font-mono">training/train.py</span>.
              </p>
            ) : (
              <>
                <select
                  value={model ?? ""}
                  onChange={(event) => {
                    setModel(event.target.value);
                    setResult(null);
                  }}
                  className="min-h-[36px] w-full rounded-md border border-line bg-card px-2 font-mono text-xs"
                >
                  {models.map((m) => (
                    <option key={m.name} value={m.name}>
                      {m.name}
                    </option>
                  ))}
                </select>
                <p className="mt-1.5 text-[11px] leading-snug text-muted-fg">
                  {models.find((m) => m.name === model)?.description}
                </p>
                {result ? (
                  <p className="mt-1.5 text-[11px] leading-snug text-muted-fg">
                    Knows: <span className="font-mono text-fg">{result.classes.join(", ")}</span>
                  </p>
                ) : null}
              </>
            )}
          </section>

          <section className="card flex flex-col" aria-labelledby="identify-source-heading">
            <div className="border-b border-line px-3 py-2">
              <h2 id="identify-source-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Source
              </h2>
            </div>
            <div className="flex gap-1 border-b border-line p-2" role="radiogroup" aria-label="Identify source">
              {SOURCES.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={source === id}
                  onClick={() => {
                    setSource(id);
                    setAuto(false);
                    setResult(null);
                  }}
                  className={`flex min-h-[36px] flex-1 items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-medium transition-colors duration-200 ${
                    source === id ? "bg-primary text-primary-fg" : "text-muted-fg hover:bg-muted hover:text-fg"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden />
                  {label}
                </button>
              ))}
            </div>

            <div className="p-3 text-xs">
              {source === "camera" ? (
                <div className="flex gap-1">
                  <select
                    aria-label="Camera"
                    value={cameraIndex}
                    onChange={(event) => {
                      setCameraIndex(Number(event.target.value));
                      setResult(null);
                    }}
                    className="min-h-[36px] min-w-0 flex-1 rounded-md border border-line bg-card px-2"
                  >
                    {(cameras ?? []).some((cam) => cam.index === cameraIndex) ? null : (
                      <option value={cameraIndex}>Camera {cameraIndex}</option>
                    )}
                    {(cameras ?? []).map((cam) => (
                      <option key={cam.index} value={cam.index}>
                        Camera {cam.index} · {cam.width} × {cam.height}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => void loadCameras()}
                    aria-label="Look for cameras again"
                    title="Look for cameras again"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-line text-muted-fg hover:bg-muted hover:text-fg"
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                  </button>
                </div>
              ) : null}

              {source === "stored" ? (
                <select
                  aria-label="Photo"
                  value={storedName ?? ""}
                  onChange={(event) => {
                    setStoredName(event.target.value);
                    setResult(null);
                  }}
                  className="min-h-[36px] w-full rounded-md border border-line bg-card px-2 font-mono"
                >
                  {stored.map((entry) => (
                    <option key={entry.name} value={entry.name}>
                      {entry.name}
                    </option>
                  ))}
                </select>
              ) : null}

              {source === "upload" ? (
                <>
                  <input
                    ref={fileInput}
                    type="file"
                    accept="image/*"
                    className="sr-only"
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      if (!file) return;
                      setUploadUrl((old) => {
                        if (old) URL.revokeObjectURL(old);
                        return URL.createObjectURL(file);
                      });
                      void run(file);
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => fileInput.current?.click()}
                    disabled={!model || busy}
                    className="flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-md border border-line px-2 font-medium text-muted-fg hover:bg-muted hover:text-fg disabled:opacity-40"
                  >
                    <Upload className="h-3.5 w-3.5" aria-hidden />
                    Choose a photo
                  </button>
                  <p className="mt-1.5 text-[11px] text-muted-fg">Uploads are only looked at, never saved.</p>
                </>
              ) : null}
            </div>
          </section>

          <section className="card p-3" aria-label="Identify">
            <label htmlFor="identify-confidence" className="mb-1 flex items-baseline justify-between text-xs font-medium">
              <span>{summary ? "Count parts above" : "Show boxes above"}</span>
              <span className="tnum text-muted-fg">{Math.round(confidence * 100)}%</span>
            </label>
            <input
              id="identify-confidence"
              type="range"
              min={0.05}
              max={0.95}
              step={0.05}
              value={confidence}
              onChange={(event) => setConfidence(Number(event.target.value))}
              className="mb-3 h-1.5 w-full cursor-pointer appearance-none rounded-full bg-muted accent-[var(--accent)]"
            />
            {source === "upload" ? null : (
              <button
                type="button"
                onClick={() => void run()}
                disabled={!model || busy || auto}
                className="flex min-h-[44px] w-full items-center justify-center gap-2 rounded-md bg-accent px-3 text-sm font-semibold text-accent-fg hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy && !auto ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <ScanSearch className="h-4 w-4" aria-hidden />}
                Identify
              </button>
            )}
            {source === "camera" ? (
              <button
                type="button"
                onClick={() => setAuto((on) => !on)}
                disabled={!model}
                aria-pressed={auto}
                className={`mt-2 flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-md border px-2 text-xs font-medium disabled:opacity-40 ${
                  auto ? "border-accent bg-muted text-fg" : "border-line text-muted-fg hover:bg-muted hover:text-fg"
                }`}
              >
                {auto ? <Pause className="h-3.5 w-3.5" aria-hidden /> : <Play className="h-3.5 w-3.5" aria-hidden />}
                {auto ? "Stop auto" : "Auto — keep identifying"}
              </button>
            ) : null}
          </section>
        </div>

        {/* Frame */}
        <div className="lg:col-span-6">
          <section className="card p-3" aria-labelledby="identify-frame-heading">
            <div className="mb-2 flex items-baseline gap-2">
              <h2 id="identify-frame-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Frame
              </h2>
              {auto ? (
                <span className="flex items-center gap-1.5 text-[11px] font-medium text-fail">
                  <span className="live-dot h-1.5 w-1.5 rounded-full bg-fail" aria-hidden />
                  AUTO
                </span>
              ) : null}
              <div
                role="radiogroup"
                aria-label="How results are shown"
                className="ml-auto flex rounded-md border border-line p-0.5"
              >
                {(
                  [
                    ["summary", "Summary"],
                    ["boxes", "Boxes"],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    role="radio"
                    aria-checked={display === id}
                    onClick={() => chooseDisplay(id)}
                    className={`min-h-[28px] rounded px-2.5 text-[11px] font-medium transition-colors duration-200 ${
                      display === id ? "bg-primary text-primary-fg" : "text-muted-fg hover:text-fg"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            {summary ? (
              <div
                aria-live="polite"
                className={`mb-2 rounded-md border px-4 py-3 text-center ${
                  !result
                    ? "border-line text-muted-fg"
                    : result.detections.length
                      ? "border-pass-line bg-pass-bg text-pass"
                      : "border-line bg-muted text-muted-fg"
                }`}
              >
                <p className="text-xl font-semibold leading-tight sm:text-2xl">
                  {busy && !result ? "Looking…" : (sentence ?? "Show a part and press Identify")}
                </p>
              </div>
            ) : null}
            <ZoneOverlay
              src={frameUrl}
              zones={summary ? [] : zones}
              referenceSize={result?.image_size ?? [1280, 720]}
              emptyHint={
                source === "camera"
                  ? "The camera could not be opened. Pick another camera, or press Reconnect."
                  : source === "upload"
                    ? "Choose a photo to identify."
                    : "Pick a photo and press Identify."
              }
            />
            {source === "camera" ? (
              <div className="mt-2 flex items-center gap-2 text-[11px] text-muted-fg">
                <span className="leading-snug">
                  {result
                    ? auto
                      ? "Labels refresh about once a second."
                      : "Labels are from your last Identify — press it again after moving the part."
                    : "Hold a part in view and press Identify, or turn on Auto."}
                </span>
                <button
                  type="button"
                  onClick={() => setStreamKey((key) => key + 1)}
                  className="ml-auto inline-flex shrink-0 items-center gap-1 rounded border border-line px-2 py-1 font-medium hover:bg-muted hover:text-fg"
                >
                  <RefreshCw className="h-3 w-3" aria-hidden />
                  Reconnect
                </button>
              </div>
            ) : null}
          </section>
        </div>

        {/* Results */}
        <div className="lg:col-span-3">
          <section className="card" aria-labelledby="identify-results-heading">
            <div className="border-b border-line px-3 py-2">
              <h2 id="identify-results-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                What it sees
              </h2>
            </div>
            {!result ? (
              <p className="px-3 py-6 text-center text-xs text-muted-fg">Nothing identified yet.</p>
            ) : result.detections.length === 0 ? (
              <p className="px-3 py-6 text-center text-xs leading-relaxed text-muted-fg">
                Nothing above {Math.round(result.confidence_threshold * 100)}%. Lower the slider, or try another
                angle or more light.
              </p>
            ) : summary ? (
              <ul className="divide-y divide-line">
                {Object.entries(result.counts).map(([name, n]) => (
                  <li key={name} className="flex items-baseline gap-3 px-3 py-3">
                    <span className="tnum text-3xl font-semibold leading-none">{n}</span>
                    <span className="text-base capitalize">{partName(name, n)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <>
                <ul className="divide-y divide-line">
                  {Object.entries(result.counts).map(([name, n]) => (
                    <li key={name} className="flex items-center gap-2 px-3 py-2 text-sm">
                      <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: colourFor(classes, name) }} aria-hidden />
                      <span className="font-mono">{name}</span>
                      <span className="tnum ml-auto font-mono font-semibold">× {n}</span>
                    </li>
                  ))}
                </ul>
                <ul className="max-h-[300px] divide-y divide-line/60 overflow-y-auto border-t border-line scrollbar-thin">
                  {result.detections.map((d, index) => (
                    <li key={index} className="flex items-baseline gap-2 px-3 py-1.5 text-xs">
                      <span className="font-mono font-semibold">{index + 1}</span>
                      <span className="font-mono">{d.class_name}</span>
                      <span className="tnum ml-auto font-mono text-muted-fg">{Math.round(d.confidence * 100)}%</span>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <p className="border-t border-line px-3 py-2 text-[11px] leading-relaxed text-muted-fg">
              The model only knows the parts it was trained on, and names anything else as the closest of those — or
              nothing. Photos are never saved; each result is written to the log below.
            </p>
          </section>

          <section className="card mt-3 flex flex-col" aria-labelledby="identify-log-heading">
            <div className="flex items-center gap-2 border-b border-line px-3 py-2">
              <h2 id="identify-log-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
                Log
              </h2>
              <span className="tnum text-[11px] text-muted-fg">
                {logTotal > LOG_SHOWN ? `latest ${LOG_SHOWN} of ${logTotal}` : `${logTotal} ${logTotal === 1 ? "result" : "results"}`}
              </span>
              <button
                type="button"
                onClick={() => void loadLog()}
                aria-label="Reload the log"
                title="Reload the log"
                className="ml-auto flex h-7 w-7 items-center justify-center rounded-md text-muted-fg hover:bg-muted hover:text-fg"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden />
              </button>
            </div>
            {logError ? (
              <p className="px-3 py-4 text-xs text-fail">{logError}</p>
            ) : log === null ? (
              <p className="px-3 py-4 text-center text-xs text-muted-fg">Loading…</p>
            ) : log.length === 0 ? (
              <p className="px-3 py-4 text-center text-xs leading-relaxed text-muted-fg">
                No results yet. Every Identify is written here with its time, picture and model.
              </p>
            ) : (
              <ol className="max-h-[360px] divide-y divide-line/60 overflow-y-auto scrollbar-thin">
                {log.map((entry) => (
                  <li key={entry.id} className="px-3 py-2">
                    <div className="flex items-baseline gap-2">
                      <time dateTime={entry.time} className="tnum shrink-0 font-mono text-[11px] text-muted-fg">
                        {whenText(entry.time)}
                      </time>
                      <span className={`text-sm leading-snug ${entry.total ? "font-medium text-fg" : "text-muted-fg"}`}>
                        {entry.summary}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate pl-[4.25rem] text-[11px] text-muted-fg" title={`${sourceText(entry.source)} · ${entry.model}`}>
                      {sourceText(entry.source)} · {entry.model}
                      {entry.auto ? " · auto" : ""}
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
