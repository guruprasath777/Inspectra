import type {
  CameraInfo,
  CountMark,
  CountMarkRecord,
  Health,
  IdentifyLogEntry,
  IdentifyModel,
  IdentifyResult,
  HistorySummary,
  InspectionRecord,
  MarkList,
  MarkRecord,
  ProductDetail,
  ProductList,
  SourceEntry,
  ZoneMark,
} from "./types";

/**
 * In dev the UI runs on :3000 and the Python API on :8000 (CORS is open for
 * localhost). In the static export both are served by api/server.py, so the
 * base is same-origin. Override with NEXT_PUBLIC_API_BASE if you move it.
 */
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ??
  (process.env.NODE_ENV === "development" ? "http://127.0.0.1:8000" : "");

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(apiUrl(path), { cache: "no-store", ...init });
  } catch {
    throw new ApiError(
      0,
      `Cannot reach the Inspectra API at ${API_BASE || "this origin"}. Is \`python api/server.py\` running?`,
    );
  }

  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    const message =
      payload && typeof payload === "object" && "error" in payload
        ? String((payload as { error: unknown }).error)
        : `${response.status} ${response.statusText}`;
    throw new ApiError(response.status, message);
  }
  return payload as T;
}

/** `product=<id>` for endpoints that can be narrowed to one product; nothing for "all". */
function productQuery(productId: string | null | undefined, joiner: "?" | "&"): string {
  return productId ? `${joiner}product=${encodeURIComponent(productId)}` : "";
}

export const api = {
  health: () => request<Health>("/api/health"),

  products: () => request<ProductList>("/api/products"),

  product: (productId: string) => request<ProductDetail>(`/api/products/${encodeURIComponent(productId)}`),

  sources: () => request<{ sources: SourceEntry[] }>("/api/sources"),

  inspect: (body: { product_id: string; source_name?: string; simulate?: boolean; confidence?: number }) =>
    request<InspectionRecord>("/api/inspect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  upload: (file: File, productId: string) =>
    request<InspectionRecord>(
      `/api/inspect/upload?name=${encodeURIComponent(file.name)}${productQuery(productId, "&")}`,
      {
        method: "POST",
        headers: { "Content-Type": file.type || "application/octet-stream" },
        body: file,
      },
    ),

  identifyModels: () => request<{ models: IdentifyModel[]; tier: number }>("/api/identify/models"),

  identify: (body: {
    model: string;
    camera_index?: number;
    source_name?: string;
    confidence?: number;
    /** Auto mode: the server logs the result only when it changed. */
    auto?: boolean;
  }) =>
    request<IdentifyResult>("/api/identify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  identifyUpload: (file: File, model: string, confidence?: number) =>
    request<IdentifyResult>(
      `/api/identify/upload?model=${encodeURIComponent(model)}&name=${encodeURIComponent(file.name)}${
        confidence === undefined ? "" : `&confidence=${confidence}`
      }`,
      { method: "POST", headers: { "Content-Type": file.type || "application/octet-stream" }, body: file },
    ),

  /** The Identify audit log, newest first. */
  identifyLog: (limit = 100) =>
    request<{ entries: IdentifyLogEntry[]; total: number }>(`/api/identify/log?limit=${limit}`),

  cameras: () => request<{ cameras: CameraInfo[]; current: number }>("/api/cameras"),

  /**
   * Grab a frame from the camera. `inspect: false` only saves it; `numbered: true` names it
   * <label>_0001.jpg, <label>_0002.jpg … for training, and `count` says how many there are.
   */
  capture: (body: { product_id: string; label?: string; index?: number; inspect?: boolean; numbered?: boolean }) =>
    request<{ name: string; url: string; count: number; record?: InspectionRecord }>("/api/camera/capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  history: (limit = 50, productId?: string | null) =>
    request<{ records: InspectionRecord[] }>(`/api/history?limit=${limit}${productQuery(productId, "&")}`),

  summary: (productId?: string | null) =>
    request<HistorySummary>(`/api/history/summary${productQuery(productId, "?")}`),

  clearHistory: (productId?: string | null) =>
    request<{ cleared: number }>(`/api/history${productQuery(productId, "?")}`, { method: "DELETE" }),

  marks: (productId: string) => request<MarkList>(`/api/marks${productQuery(productId, "?")}`),

  mark: (productId: string, image: string) =>
    request<{ record: MarkRecord | null; image_size: [number, number] | null }>(
      `/api/marks/${encodeURIComponent(image)}${productQuery(productId, "?")}`,
    ),

  saveMark: (productId: string, image: string, body: { image_size: [number, number]; zones: ZoneMark[] }) =>
    request<MarkRecord>(`/api/marks/${encodeURIComponent(image)}${productQuery(productId, "?")}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  /** Marks for one photo of a count product: free boxes instead of zones. */
  countMark: (productId: string, image: string) =>
    request<{ record: CountMarkRecord | null; image_size: [number, number] | null }>(
      `/api/marks/${encodeURIComponent(image)}${productQuery(productId, "?")}`,
    ),

  /** Boxes the product's own model finds on a photo, to start marking from. Nothing is saved. */
  suggestCountMarks: (productId: string, image: string) =>
    request<{ model: string; image_size: [number, number]; boxes: (CountMark & { confidence: number })[] }>(
      `/api/marks/${encodeURIComponent(image)}/suggest${productQuery(productId, "?")}`,
    ),

  saveCountMark: (productId: string, image: string, body: { image_size: [number, number]; boxes: CountMark[] }) =>
    request<CountMarkRecord>(`/api/marks/${encodeURIComponent(image)}${productQuery(productId, "?")}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  setZoneMap: (
    productId: string,
    body: { image: string; image_size: [number, number]; zones: ZoneMark[] },
  ) =>
    request<ProductDetail>(`/api/products/${encodeURIComponent(productId)}/zone-map`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};
