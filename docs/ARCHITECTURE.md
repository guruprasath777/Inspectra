# Inspectra — Architecture & Project Details

Nov 14, 2026 · Online version: https://claude.ai/artifact/LL3LETbnLztDbR9FxRsr4q

## Project overview

Inspectra is an AI visual inspection system that photographs a manufactured assembly, checks every inspection zone for the right component, and returns PASS or REJECT with the reason per zone. The first product is **P01 · Brolaviya tripod**: 18 zones, 18 components, 13 detector classes.

**Key features**

- **Product catalog as data** — each product is one JSON file in `config/products/` (components, zones, expected assembly); new products need no code.
- **Expected-vs-detected engine** — per-zone status PASS, MISSING, WRONG_COMPONENT or LOW_CONFIDENCE; matches on exact `variant` or on `category`.
- **Tiered runtime** — the API boots on bare Python (Tier 0), adds webcam with OpenCV (Tier 1), and real YOLO detection with Ultralytics (Tier 2).
- **Honest verdicts** — a real photo is never given a made-up verdict; without a trained model it returns **NOT inspected**.
- **Operator web console** — Console, Products, Mark (labelling) and History screens.
- **In-app labelling** — the Mark page saves per-photo marks; YOLO labels are generated from them.

**Status (from PROGRESS.md, last updated 2026-09-24):** inspection logic (Step 9) and the interface (Step 11) are done; dataset collection is blocked on the webcam rig; the project is on hold while P01 is replaced by a new object with a fixture-free, count-based design. 32 tests pass.

## Key tools & technologies

The backend is Python with a stdlib HTTP server; computer vision runs on Ultralytics YOLO + PyTorch on the GPU; the console is Next.js + React + Tailwind, built to static files served by the same Python process.

| Category | Tool | Version (this PC) | What it does in Inspectra |
| --- | --- | --- | --- |
| Language | Python | 3.10+ (system 3.13) | All backend, pipeline, engine and tests |
| API server | Python stdlib `http.server` | built-in | Dependency-free REST API + serves the built UI (`api/server.py`) |
| Object detection | Ultralytics YOLO (YOLOv8n) | 8.4.152 | Detects components in each zone crop; fine-tuned model planned at `models/inspectra_yolo.pt` |
| Deep learning | PyTorch + torchvision (CUDA 13.0) | 2.14.0 / 0.29.0 | YOLO inference and training on the GPU |
| Image processing | OpenCV (`opencv-python`) | 5.0.0 | Webcam capture, live view, alignment and ROI cropping |
| Numerics | NumPy | 2.5.2 | Image arrays for the pipeline |
| Hardware | NVIDIA RTX 2050 laptop GPU (4 GB) | driver 595.79 | Runs YOLO on `cuda:0` |
| Frontend framework | Next.js (App Router) | 15 | Operator console: Console, Products, Mark, History |
| UI library | React | 19 | Components such as `Console`, `VerdictPanel`, `ZoneOverlay`, `MarkCanvas` |
| Language (web) | TypeScript | 5.7 | Typed API client and components (`web/lib/api.ts`, `types.ts`) |
| Styling | Tailwind CSS (+ PostCSS) | 4 | Dense dashboard styling from the design tokens |
| Icons | lucide-react | 0.469 | UI icons |
| Runtime / build | Node.js + npm | 22.17 / 11.10 | Dev server and static build into `web/out` |
| Data storage | JSON / JSONL files | — | Products (`config/products/*.json`), marks (`data/annotations/`), history (`data/history.jsonl`) |
| Testing | Custom runner (`tests/run_all.py`) | — | 32 tests without pytest |
| Environment | Python `venv` (`.venv`) | ~5 GB | Isolates the CV stack so Tier 0 runs on bare Python |
| Design | `design-system/inspectra/MASTER.md` | — | Colour, type and layout tokens for the console |

## System architecture

A single Python process (`api/server.py`) serves both the built web console and the REST API, and runs the inspection pipeline in-process; there is no database and no Node runtime in production.

![Inspectra architecture · 4 layers](architecture_diagram.png)

**Data flow for one inspection:** the operator picks a product and a source in the console → `POST /api/inspect` → `inspector.py` loads the product file, gets the image (webcam, upload or stored photo), aligns it and crops each zone → YOLO detects a component per zone → `engine.py` compares detected vs expected and returns PASS/REJECT with a per-zone status → `store.py` appends the result to `history.jsonl` → the console shows the verdict, zone overlay and checklist.

**Safety guard:** if the CV stack is missing, no detector exists, or the model knows none of the product's classes, `inspector.py` raises `NotInspected` and the photo gets no verdict. The Simulate demo uses invented detections but the real engine, and is labelled Simulated.

## Project structure

The working project is `E:\inspectra\inspectra`; about 3,000 lines of Python plus the Next.js app.

| Folder / file | Purpose |
| --- | --- |
| `config/products/*.json` | One file per product: components, zones (`[x, y, w, h]` boxes), `match_on` |
| `config/catalog.py` | Loads and validates product files; a broken file is reported, not fatal |
| `config/components.py` | Component model: `category` vs exact `variant` |
| `config/settings.py` | Camera index, paths, model paths, thresholds (0.4 detect, 0.5 accept) |
| `capture/` | `capture_images.py` (webcam dataset capture), `list_cameras.py`, `make_test_frame.py` (synthetic frames) |
| `pipeline/align.py` | Part alignment / perspective correction (`align_part()` is still a no-op) |
| `pipeline/roi.py` | Crops each inspection zone from the frame |
| `detection/detector.py` | `ComponentDetector`: YOLO wrapper |
| `inspection/engine.py` | Pure expected-vs-detected logic → per-zone status + overall PASS/FAIL |
| `inspection/report.py` | Formats results |
| `api/server.py` | Stdlib HTTP server: REST routes + static UI |
| `api/inspector.py` | Orchestrates the pipeline; simulated-detection demo; `NotInspected` guard |
| `api/capabilities.py` | Detects the runtime tier (numpy / opencv / ultralytics) |
| `api/camera.py` | Ref-counted webcam handle for live view |
| `api/marks.py` | Mark-page storage, YOLO label generation (`yolo_lines`), zone-map rewrite |
| `api/store.py` | Inspection history in `data/history.jsonl` |
| `ui/run_inspection.py` | CLI: runs the full pipeline on one image |
| `web/app`, `web/components`, `web/lib` | Next.js pages, React components, typed API client |
| `data/images`, `data/annotations` | Photos (5 phone shots, 2 synthetic) and per-photo marks |
| `models/` | Fine-tuned weights (empty for now) |
| `tests/` | Engine, catalog, inspector and marks tests |
| `docs/PLAN.md`, `PROGRESS.md` | The 12-step plan and the living progress tracker |

**Main API routes:** `GET /api/health`, `/api/products`, `/api/products/{id}`, `/api/config`, `/api/sources`; `POST /api/inspect`, `/api/inspect/upload`; `GET /api/camera/stream`, `POST /api/camera/capture`; `GET`/`DELETE /api/history`, `GET /api/history/summary`; `GET`/`POST /api/marks/...`; `POST /api/products/{id}/zone-map`.

## Setup and run

Run everything from `E:\inspectra\inspectra`. The console starts on bare Python; real inspection needs the CV stack in `.venv`.

1. Create the environment: `python -m venv .venv`
2. Install PyTorch first, from the CUDA index: `.venv\Scripts\python.exe -m pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cu130`
3. Install the CV stack: `.venv\Scripts\python.exe -m pip install --no-cache-dir ultralytics numpy opencv-python`
4. Start the server: `.venv\Scripts\python.exe api/server.py` (add `--host 0.0.0.0 --port 8000` for network access), then open http://127.0.0.1:8000
5. Frontend development: `python api/server.py` plus `npm run dev --prefix web` (http://localhost:3000); rebuild with `npm.cmd run build --prefix web`
6. Run the tests: `python tests/run_all.py`

| Tier | Installed | What works |
| --- | --- | --- |
| 0 | stdlib only | Products, zone maps, history, Simulate demo |
| 1 | + numpy, opencv-python | Webcam live view and capture (photos come back NOT inspected) |
| 2 | + ultralytics | Real YOLO detection on photos, uploads and captures |

## Gaps and next steps

The project is on hold (since 2026-09-24) until the replacement object is described; the next build is fixture-free, phone-photo, count-based inspection.

- [ ] Describe the new object and its parts (replaces P01)
- [ ] Collect and mark a dataset (plan: 300–500 photos for the new design)
- [ ] Write the dataset builder (marks → YOLO labels, 70/15/15 split, `data.yaml`)
- [ ] Write the training script for the 4 GB RTX 2050 → `models/inspectra_yolo.pt`
- [ ] Measure precision, recall, false rejection and defect escape rate on held-out photos
- [ ] Implement `align_part()` and draw detector boxes in the console
- [ ] Damage / anomaly detection (plan Step 10)

Known risks: small parts (~19 px bolt heads at 1080p), hidden faces a single camera cannot see, and the untested capture tools.
