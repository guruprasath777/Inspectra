/** Shapes returned by api/server.py. Kept in one place so a backend change
 *  surfaces as a type error rather than an undefined at runtime. */

export type ZoneStatus = "PASS" | "MISSING" | "WRONG_COMPONENT" | "LOW_CONFIDENCE";

/** A count product's per-part status: EXTRA means more were found than it has. */
export type CountStatus = "PASS" | "MISSING" | "LOW_CONFIDENCE" | "EXTRA";

/** Any status a zone or a count can show. */
export type CheckStatus = ZoneStatus | CountStatus;

/** zones: each part is checked in its own fixed box · count: parts are counted over the whole frame. */
export type ProductMode = "zones" | "count";

export type Overall = "PASS" | "REJECT";

/** How exact a detection must be: the exact part, or only its kind (plan §14). */
export type MatchOn = "variant" | "category";

export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface ZoneResult {
  zone_id: string;
  /** Absent on records written before products existed. */
  location?: string;
  expected_component_id: string;
  expected_component_name: string;
  expected_category: string;
  /** Absent on records written before products existed. */
  expected_variant?: string;
  detected_class: string | null;
  confidence: number | null;
  status: ZoneStatus;
  box: Box | null;
}

/** One part counted on a count product, e.g. "screw: 3 of 4". */
export interface CountResult {
  /** The detector class counted. */
  label: string;
  component_ids: string[];
  name: string;
  location: string;
  expected: number;
  /** Detections at or above the accept threshold. */
  found: number;
  /** Detections below it, not counted. */
  doubtful: number;
  status: CountStatus;
}

/** One box the detector found in the whole frame (count products). */
export interface DetectionBox {
  class_name: string;
  confidence: number;
  box: Box;
}

export interface SourceRef {
  kind: "file" | "camera" | "upload" | "simulated";
  name: string | null;
  url: string | null;
}

export interface InspectionRecord {
  id: string;
  timestamp: string;
  /** Absent on records written before products existed. */
  product_id?: string;
  product_name?: string;
  overall: Overall;
  /** Absent on records written before count products existed, which are all zones records. */
  mode?: ProductMode;
  /** Empty for count records. */
  zones: ZoneResult[];
  /** Count records only. */
  counts?: CountResult[];
  detections?: DetectionBox[];
  unexpected?: Record<string, number>;
  source: SourceRef;
  simulated: boolean;
  match_on?: MatchOn;
  confidence_threshold: number;
  min_accept_confidence: number;
  duration_ms: number;
  weights: string | null;
  tier: number;
  notes: string[];
  report_text: string;
}

export interface Capabilities {
  numpy: boolean;
  opencv: boolean;
  ultralytics: boolean;
  tier: number;
  can_read_images: boolean;
  can_detect: boolean;
  missing: string[];
}

export interface Health {
  status: string;
  capabilities: Capabilities;
  camera: { index: number; open: boolean; available: boolean };
  images_dir: string;
  image_count: number;
  product_count: number;
  static_ui: boolean;
}

/** A webcam index that opened, from GET /api/cameras. OpenCV can't read device names. */
export interface CameraInfo {
  index: number;
  width: number;
  height: number;
  /** Already open for the live view. */
  in_use: boolean;
}

/** A trained model in models/ that the Identify tab can use. */
export interface IdentifyModel {
  name: string;
  description: string;
  size_mb: number;
}

/** What a model found in one frame on the Identify tab. No verdict: just names and boxes. */
export interface IdentifyResult {
  model: string;
  /** Every class the model knows. */
  classes: string[];
  confidence_threshold: number;
  image_size: [number, number];
  detections: DetectionBox[];
  /** Class -> how many were found, most first. */
  counts: Record<string, number>;
  duration_ms: number;
  /** The analysed frame as a data URL, for camera frames (the browser has no other copy). */
  frame?: string;
  /** The audit-log line this result was written as; null when auto mode saw no change. */
  log_entry?: IdentifyLogEntry | null;
}

/** One line of the Identify audit log (data/identify_log.jsonl). */
export interface IdentifyLogEntry {
  id: string;
  /** Local time, ISO format to the second. */
  time: string;
  model: string;
  source: { kind: "camera"; index: number } | { kind: "stored" | "upload"; name: string };
  auto: boolean;
  /** Plain words, e.g. "1 nut and 2 bolts found". */
  summary: string;
  counts: Record<string, number>;
  total: number;
  confidence_threshold: number;
}

export interface ReferenceImage {
  name: string;
  url: string | null;
  exists: boolean;
}

export interface ProductSummary {
  id: string;
  name: string;
  description: string;
  /** File name in config/products/. */
  file: string;
  mode: ProductMode;
  zone_count: number;
  component_count: number;
  /** How many parts a complete count product shows; 0 for zones products. */
  count_total: number;
  match_on: MatchOn;
  reference_image: ReferenceImage | null;
  issue_count: number;
}

export interface ZoneDef extends Box {
  id: string;
  location: string;
  expected_component_id: string;
}

export interface ComponentDef {
  id: string;
  name: string;
  category: string;
  variant: string;
}

export interface CountDef {
  component_id: string;
  expected: number;
  location: string;
  name: string;
  category: string;
  variant: string;
}

export interface ProductIssue {
  level: "warning";
  message: string;
  zone?: string;
  component?: string;
}

export interface PipelineSettings {
  confidence_threshold: number;
  min_accept_confidence: number;
  capture_resolution: [number, number];
  default_camera_index: number;
  pretrained_model: string;
  fine_tuned_model: string;
  fine_tuned_model_exists: boolean;
}

export interface ProductDetail extends ProductSummary {
  reference_resolution: [number, number];
  /** The part of the reference frame worth showing, when the product defines one. */
  view_box: Box | null;
  zones: ZoneDef[];
  components: ComponentDef[];
  /** Count products only: what to count and how many. */
  counts: CountDef[];
  expected_assembly: Record<string, string>;
  issues: ProductIssue[];
  settings: PipelineSettings;
}

export interface ProductList {
  products: ProductSummary[];
  default_product_id: string | null;
  /** One message per product file that failed to load. */
  errors: string[];
}

export interface SourceEntry {
  name: string;
  size_bytes: number;
  modified: string;
  url: string;
}

/** A zone's box in photo pixels: x, y, width, height. */
export type BoxTuple = [number, number, number, number];

/** present: the expected part is there · missing: nothing is · wrong: another part is (§14). */
export type MarkState = "present" | "missing" | "wrong";

export interface ZoneMark {
  zone: string;
  box: BoxTuple;
  state: MarkState;
  /** The variant that is really there, when state is "wrong". */
  actual?: string;
}

export interface MarkRecord {
  image: string;
  product_id: string;
  image_size: [number, number];
  zones: ZoneMark[];
  updated: string;
}

/** A free box round one visible part, on a count product's photo. */
export interface CountMark {
  box: BoxTuple;
  /** Detector class, one of MarkList.classes. */
  label: string;
}

export interface CountMarkRecord {
  image: string;
  product_id: string;
  mode: "count";
  image_size: [number, number];
  boxes: CountMark[];
  updated: string;
}

export interface MarkImage extends SourceEntry {
  /** Read from the file header; null for formats the API can't size. */
  image_size: [number, number] | null;
  marked: boolean;
  /** Marked before the product's zones changed. */
  outdated: boolean;
  missing: number;
  wrong: number;
  /** Count products: how many boxes the photo has. */
  boxes?: number;
  updated: string | null;
  error: string | null;
}

export interface MarkList {
  product_id: string;
  mode: ProductMode;
  /** Detector classes, in label-id order. */
  classes: string[];
  /** Count products: how many of each class a complete part shows. */
  expected_per_class: Record<string, number>;
  images: MarkImage[];
}

export interface HistorySummary {
  total: number;
  passed: number;
  rejected: number;
  pass_rate: number | null;
  status_counts: Partial<Record<CheckStatus, number>>;
  zone_failures: Record<string, number>;
}
