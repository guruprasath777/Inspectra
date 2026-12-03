"use client";

import { useRef } from "react";
import { Camera, FlaskConical, Images, Loader2, RefreshCw, Upload } from "lucide-react";

import { formatBytes, formatTime } from "@/lib/format";
import type { CameraInfo, Health, SourceEntry } from "@/lib/types";

export type SourceMode = "live" | "stored" | "simulate";

const MODES: { id: SourceMode; label: string; icon: typeof Camera }[] = [
  { id: "live", label: "Live", icon: Camera },
  { id: "stored", label: "Stored", icon: Images },
  { id: "simulate", label: "Simulate", icon: FlaskConical },
];

export function SourcePanel({
  mode,
  onModeChange,
  health,
  sources,
  selectedSource,
  onSelectSource,
  onUpload,
  busy,
  cameras,
  camerasLoading,
  cameraIndex,
  onCameraChange,
  onRefreshCameras,
}: {
  mode: SourceMode;
  onModeChange: (mode: SourceMode) => void;
  health: Health | null;
  sources: SourceEntry[];
  selectedSource: string | null;
  onSelectSource: (name: string) => void;
  onUpload: (file: File) => void;
  busy: boolean;
  /** null until the list has been fetched. */
  cameras: CameraInfo[] | null;
  camerasLoading: boolean;
  cameraIndex: number;
  onCameraChange: (index: number) => void;
  onRefreshCameras: () => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const cameraReady = health?.capabilities.can_read_images ?? false;

  return (
    <section className="card flex flex-col" aria-labelledby="source-heading">
      <div className="border-b border-line px-3 py-2">
        <h2 id="source-heading" className="text-xs font-semibold uppercase tracking-wide text-muted-fg">
          Source
        </h2>
      </div>

      <div
        className="flex gap-1 border-b border-line p-2"
        role="radiogroup"
        aria-label="Inspection source"
      >
        {MODES.map(({ id, label, icon: Icon }) => {
          const active = mode === id;
          const disabled = id === "live" && !cameraReady;
          return (
            <button
              key={id}
              type="button"
              role="radio"
              aria-checked={active}
              disabled={disabled}
              onClick={() => onModeChange(id)}
              title={disabled ? "Live view needs numpy + opencv-python installed." : undefined}
              className={`flex min-h-[36px] flex-1 items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-medium transition-colors duration-200 ${
                active
                  ? "bg-primary text-primary-fg"
                  : "text-muted-fg hover:bg-muted hover:text-fg disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-muted-fg"
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden />
              {label}
            </button>
          );
        })}
      </div>

      {mode === "live" ? (
        <div className="flex flex-col gap-2 px-3 py-3 text-xs leading-relaxed text-muted-fg">
          <div>
            <label htmlFor="camera-index" className="mb-1 block font-medium text-fg">
              Camera
            </label>
            <div className="flex gap-1">
              <select
                id="camera-index"
                value={cameraIndex}
                disabled={busy}
                onChange={(event) => onCameraChange(Number(event.target.value))}
                className="min-h-[36px] min-w-0 flex-1 rounded-md border border-line bg-card px-2 text-xs text-fg"
              >
                {/* Keep the current index selectable even before the list arrives or if it isn't found. */}
                {(cameras ?? []).some((cam) => cam.index === cameraIndex) ? null : (
                  <option value={cameraIndex}>Camera {cameraIndex}</option>
                )}
                {(cameras ?? []).map((cam) => (
                  <option key={cam.index} value={cam.index}>
                    Camera {cam.index}
                    {cam.width && cam.height ? ` · ${cam.width} × ${cam.height}` : ""}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={onRefreshCameras}
                disabled={camerasLoading || busy}
                aria-label="Look for cameras again"
                title="Look for cameras again"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-line text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg disabled:opacity-40"
              >
                {camerasLoading ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                ) : (
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden />
                )}
              </button>
            </div>
            <p className="mt-1 text-[11px]">
              {camerasLoading
                ? "Looking for cameras…"
                : cameras === null
                  ? "Cameras are listed by number — switch and watch the frame to see which is which."
                  : cameras.length === 0
                    ? "No cameras found. Check one is plugged in and not open in another app."
                    : `${cameras.length} found. Cameras are listed by number — switch and watch the frame to see which is which.`}
            </p>
          </div>
          <p>
            Capture grabs a frame from this camera, saves it to <span className="font-mono">data/images</span>,
            and inspects it immediately.
          </p>
        </div>
      ) : null}

      {mode === "simulate" ? (
        <div className="px-3 py-3 text-xs leading-relaxed text-muted-fg">
          <p>
            Generates plausible detections and runs them through the{" "}
            <span className="font-mono">inspection/engine.py</span> verdict logic. Use it to exercise
            the console before the camera and model are in place.
          </p>
        </div>
      ) : null}

      {mode === "stored" ? (
        <>
          <div className="max-h-[280px] overflow-y-auto scrollbar-thin">
            {sources.length === 0 ? (
              <p className="px-3 py-4 text-xs leading-relaxed text-muted-fg">
                No images in <span className="font-mono">data/images</span> yet. Upload one below, or
                capture with <span className="font-mono">capture/capture_images.py</span>.
              </p>
            ) : (
              <ul>
                {sources.map((source) => {
                  const active = selectedSource === source.name;
                  return (
                    <li key={source.name}>
                      <button
                        type="button"
                        onClick={() => onSelectSource(source.name)}
                        aria-pressed={active}
                        className={`flex w-full items-baseline gap-2 border-b border-line/60 px-3 py-2 text-left transition-colors duration-150 ${
                          active ? "bg-muted" : "hover:bg-muted/60"
                        }`}
                      >
                        <span className="min-w-0 flex-1 truncate font-mono text-xs">{source.name}</span>
                        <span className="tnum shrink-0 text-[11px] text-muted-fg">
                          {formatBytes(source.size_bytes)}
                        </span>
                        <span className="tnum shrink-0 text-[11px] text-muted-fg">
                          {formatTime(source.modified)}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="border-t border-line p-2">
            <input
              ref={fileInput}
              type="file"
              accept="image/*"
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) onUpload(file);
                event.target.value = "";
              }}
            />
            <button
              type="button"
              disabled={busy || !(health?.capabilities.can_read_images ?? false)}
              onClick={() => fileInput.current?.click()}
              title={
                health?.capabilities.can_read_images
                  ? undefined
                  : "Uploads need numpy + opencv-python installed."
              }
              className="flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-md border border-line px-2 py-1.5 text-xs font-medium text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Upload className="h-3.5 w-3.5" aria-hidden />
              Upload an image
            </button>
          </div>
        </>
      ) : null}
    </section>
  );
}
