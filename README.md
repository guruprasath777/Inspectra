# Inspectra

AI visual inspection and component verification. A photo of a part goes in, a trained YOLO model
finds its components, and the inspection engine compares what was found with what should be there.
The answer is **PASS** or **REJECT**, with the reason. Two kinds of product are supported:

- **Zones products:** each part is checked in its own fixed box, on a fixture. Example: **P01 ·
  Brolaviya tripod**, with 18 zones. Now parked.
- **Count products:** the part is photographed in any pose, and the detector must find the right
  number of each part anywhere in the frame. Example: **P02 · Mettal Stone 7296 plug adapter**, 4
  back-plate screws. **This is the active product.**

An **Identify** tab also names loose parts in front of the camera (screw, bolt, nut, washer…), with
no verdict.

**Read these first when picking the project up:**

| Doc | For |
|---|---|
| [PROGRESS.md](PROGRESS.md) | **Where the work stands:** next actions, dated decisions, known gaps, session log. Update it at the end of every session |
| [docs/DEVELOPER_GUIDE.md](docs/DEVELOPER_GUIDE.md) | How the code fits together and step-by-step recipes for changes (§6.1: what a product-schema change touches) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Tech stack and architecture diagram |
| [docs/PLAN.md](docs/PLAN.md) | The agreed 12-step plan ("Step N" and "§N" in code refer to it) |

## Pipeline

```
zones product:  photo → pipeline/ (align + crop each zone) → detection/ (YOLO per zone) → inspection/engine.py (zone by zone)
count product:  photo → detection/ (YOLO on the whole frame)                             → inspection/engine.py (count per part)
                                                                    → api/ + web/ (console)  ·  ui/run_inspection.py (CLI)
```

## Quick start

All commands run from the project folder, `E:\inspectra\inspectra` on this PC.

```powershell
.venv\Scripts\python.exe api\server.py
```

Then open <http://127.0.0.1:8000>. One Python process serves the API and the built web UI. Add
`--host 0.0.0.0 --port 8000` to reach it from another machine on the network.

The web pages are pre-built in `web/out`. After changing anything under `web/`, rebuild them, then
reload the page:

```powershell
npm.cmd run build --prefix web
```

After changing Python code, **restart the server**. Product files are the exception: they're re-read
automatically.

## The console

| Page | What it's for |
|---|---|
| **Console** `/` | Pick a product and a source (**Live** camera, **Stored** photo, or **Simulate** demo), run an inspection, read the verdict. A zones product shows each zone; a count product shows "found 3 of 4" and numbered boxes where the detector found parts. **Live** has a **Camera** menu (cameras are listed by number and resolution), **Capture & inspect**, and **Capture for training** (or **Space**), which saves `p02_0001.jpg`, `p02_0002.jpg`… with no inspection |
| **Products** `/products` | Each product's checklist straight from `config/products/`: zone map on the reference photo, or "what is counted" for a count product |
| **Mark** `/mark` | Label photos for training. Zones products: fit each zone's box and mark it *There* / *Missing* / *Wrong part*. Count products: **drag a box round every part you can see**; a removed part gets no box. **Del** removes a box, **Ctrl+S** saves. **✨ Suggest boxes** fills in what the product's own model (`models/<product>.pt`) finds, unsaved, for you to fix |
| **Identify** `/identify` | **Summary** (the default) says in words what it found, e.g. "1 nut and 2 bolts found", with a big count per part; **Boxes** draws every detection with its confidence. The toggle sits above the frame and is remembered per browser. A **Log** under the results lists every past result (time, plain-language summary, picture, model), newest first; it is kept in `data/identify_log.jsonl` and survives restarts. Auto mode logs only changes. Photos themselves are never saved. Pick any trained model in `models/`, then Camera (live feed, **Auto** keeps identifying about once a second), Upload, or Stored photo. Every box is named, e.g. `hex_nut 82%`, with a count per class. No verdict; nothing saved |
| **History** `/history` | Pass rate, what fails most, and the run log, per product or for all |

**A real photo is never given a made-up verdict.** Without the CV stack, or with a model that has
never learned the product's parts, a photo comes back **NOT inspected**. The **Simulate** demo uses
invented detections through the real verdict logic, and is labelled **Simulated**.

The API runs in tiers, so the console starts even on a bare Python install:

| Tier | Installed | What works |
|---|---|---|
| 0 | stdlib only | Products, history, Mark, and the Simulate demo |
| 1 | + `numpy`, `opencv-python` | Webcam live view and capture. Photos still come back NOT inspected |
| 2 | + `ultralytics` | Real detection, Identify, training |

## Products

Everything an inspection checks comes from one JSON file per product in `config/products/`, loaded
by `config/catalog.py`. To add a product, copy a file, give it a new `id` and edit it. No code
changes, and no restart. A broken file is reported on the Products page; the others still load.

### Count product: P02 · Mettal Stone 7296 plug adapter (on hold for photos)

```json
{
  "id": "P02",
  "name": "Mettal Stone 7296 plug adapter",
  "mode": "count",
  "reference_image": "p02_ref_0001.jpg",
  "reference_resolution": [1280, 576],
  "match_on": "variant",
  "accept_confidence": 0.4,
  "components": [{ "id": "C01", "name": "Back-plate screw", "category": "screw", "variant": "screw" }],
  "counts": [{ "component": "C01", "expected": 4, "location": "Back plate, one in each corner" }]
}
```

- **`counts`**: which components to count, and how many a complete part has.
- **`accept_confidence`** (optional, 0–1): how sure the detector must be for a part to count, for
  this product only. P02 uses **0.40**, chosen by a threshold sweep (PROGRESS.md, Decisions). Other
  products use `settings.MIN_ACCEPT_CONFIDENCE` (0.5).
- **Verdict per part:**
  - **PASS:** exactly as many as expected.
  - **MISSING:** fewer.
  - **LOW_CONFIDENCE:** fewer, but faint detections could make up the gap.
  - **EXTRA:** more.

  Anything but PASS rejects the part.
- **Every visible screw counts, loose ones included** (decision, 23 Nov). Keep loose screws out of
  the frame when inspecting.

### Zones product: P01 · Brolaviya tripod (parked)

```json
{
  "id": "P01",
  "reference_image": "ref_0001.jpg",
  "reference_resolution": [1844, 4096],
  "view_box": [0, 1080, 1844, 2480],
  "match_on": "variant",
  "components": [{ "id": "C04", "name": "Long tension spring", "category": "spring", "variant": "spring_long" }],
  "zones": [{ "id": "J04", "location": "Upper arm", "component": "C04", "box": [825, 1245, 110, 800] }]
}
```

- **Zone boxes** are `[x, y, w, h]` in pixels of `reference_image`. `view_box` is the part of the
  frame the console shows. The **Mark** page can rewrite the whole zone map from one marked photo
  (**Use these boxes as the zone map**); the old file is kept in `config/products/previous/`.
- **`category` vs `variant`** (plan §14): a long spring in the short spring's zone is
  WRONG_COMPONENT when `match_on` is `"variant"`.

## Models

Models are `.pt` files in `models/`. Each product uses its own model, `models/<product>.pt`, if there
is one; otherwise it uses the shared `models/inspectra_yolo.pt`; otherwise the stock `yolov8n.pt`,
whose verdicts are refused as NOT inspected.

| Model | Knows | Trained on | How good |
|---|---|---|---|
| `p02.pt` | screw | `screws_public.pt` fine-tuned on 25 marked adapter photos | At 40% confidence: correct count on 25 of 34 photos, **no missing screw passed** |
| `screws_public.pt` | screw, screw_hole | 1,149 public photos (Fraunhofer + Zenodo, CC-BY-4.0) | Public test mAP50 0.91, but finds only 13 of 99 screws on the adapter. It's mainly useful as a starting point |
| `fasteners_merged.pt` | bolt, nut, screw, washer, wing_nut | **YOLO11s**, 640 px, 60 epochs on 4,339 real photos (4 Roboflow sets + the QM renders, `build_merged.py --skip fraunhofer,zenodo_screw`) | **Held-out test (341 photos): mAP50 0.935, precision 94%, recall 86%.** Washer 0.98, nut 0.97, bolt 0.95, screw 0.89, wing nut 0.88. Got all 3 parts right on `f01_ref_0001.jpg`. Identify's default until `f01.pt` exists. (The old synthetic-only `fasteners.pt` is kept as `runs/fasteners_v1_synthetic.pt`.) |
| `f01.pt` *(not trained yet)* | hex_nut, hex_bolt, flange_bolt | YOLO11s, pre-trained on the merged public sets, then fine-tuned on your F01 photos | Identify's main model for loose parts on a table |
| `yolov8s-worldv2.pt` | anything you name (open-vocabulary) | — | Tested and rejected for screws (PROGRESS, 23 Nov). Not offered in Identify |

The finding behind this: **public datasets alone don't recognise this adapter's screws**; they're
mostly dark metal and grayscale. **Public data plus your own photos** works best.

## Training a model

The data pipeline is stdlib only, so it runs on any Python. Training needs the `.venv`.

### 1. Take and mark photos (for a product)

1. **Console → Live**: pick the camera, then press **Space** (or **Capture for training**) for each
   shot. Vary the angle, distance, lighting and background. Take about ⅔ complete parts and ⅓ with
   parts removed.
2. **Mark**: box every visible part, and press **Save & next**.

Marks are saved in `data/annotations/<product>/<photo>.json`. They are the source of truth; YOLO
labels are always generated from them, never edited by hand.

### 2. Build the dataset

| Script | Builds | From |
|---|---|---|
| `training/build_dataset.py --product P02 --exclude p02_ref_` | `datasets/p02/` | your marked photos (`--exclude` keeps reference shots out) |
| `training/build_public.py` | `datasets/screws_public/` | the public screw sets: classes screw, screw_hole |
| `training/build_merged.py` (`--dry-run` to preview) | `datasets/fasteners_merged/` | **every** set in `datasets/public/`, mapped onto shared names: screw, bolt, nut, wing_nut, washer, screw_hole. Roboflow YOLOv8 zips in `downloads/` are unpacked first, and photos two sets share are taken once. `--classes screw,bolt,nut,wing_nut,washer` keeps only those; `--skip NAME,…` leaves sources out |

Every builder splits photos by a stable hash of the file name, so **test photos stay held out** when
more are added. Each writes `data.yaml` and a `split.json` saying where each photo went.

### 3. Train

```powershell
.venv\Scripts\python.exe training\train.py --product P02 --base screws_public.pt --imgsz 1280 --batch 4
```

```powershell
.venv\Scripts\python.exe training\train.py --dataset screws_public --imgsz 1280 --batch 4 --epochs 40
```

- `--product P02` trains `models/p02.pt`; `--dataset NAME` trains `models/NAME.pt`.
- `--base` sets the starting weights. They're looked up in `models/`, `models/weights/` (where `yolo11s.pt` is), the project folder and the
  folder above it, and only downloaded with `--allow-download`. **Starting from `screws_public.pt`
  beat starting from plain `yolov8n.pt`** for P02.
- `--imgsz 1280` keeps small screws visible in 1920 × 1080 photos. `--batch 4` fits the 4 GB RTX 2050.
- `--workers` defaults to **0 on Windows**. With 7.7 GB of RAM, more data-loader processes ran out of
  memory (error 1455, or "DataLoader worker exited unexpectedly").
- Training writes progress to `runs/<name>/`, copies the best weights into `models/`, and scores the
  held-out test split.

Roughly how long it takes on this PC: P02 (25 photos, 100 passes) about 5 minutes; public screws
(961 photos, 40 passes) about 1½ hours. **Keep the laptop plugged in and awake.** Afterwards,
restart the server so the console loads the new model.

### Public datasets (in `datasets/public/`)

| Folder | Source | Licence | Contents |
|---|---|---|---|
| `fraunhofer/` | Zenodo 17173803, Fraunhofer IPA | **CC-BY-4.0** | 821 photos of vacuum cleaners: 7,941 screws, 2,285 holes (LabelMe) |
| `zenodo_screw/` | Zenodo 19689558, Screw Detection | **CC-BY-4.0** | 328 grayscale photos: 1,234 screws, 1,248 missing-screw holes (YOLOv8) |
| `qm_fasteners/` | Hugging Face `quailrobot/fasteners-v1-sample` | **CC-BY-NC-SA-4.0 (non-commercial)** | 300 synthetic renders, 6 fastener classes |
| *(pending)* | Roboflow "Fastener Object Detection" | check on its page | 1,901 real photos, 9 classes. Download it yourself as **YOLOv8** into `downloads/` |

CC-BY sets need a credit if a model trained on them ships. The non-commercial set must not be used
in a commercial product. Checked and **not** used: WEEE and Cross-Recessed (no licence), PCBA (not
publicly available), MVTec AD (non-commercial, anomaly detection).

## Checking your work

```powershell
python tests\run_all.py
```

All 65 tests run without pytest, under both the system Python and the `.venv`. For the web UI:

```powershell
npm.cmd run typecheck --prefix web
```

Then `npm.cmd run build --prefix web`.

- **Browser checks:** copy the project (without `.venv`, `node_modules`, `.next`, `datasets`, `runs`)
  to a scratch folder and run *that* server on another port. Test clicks then won't write to the real
  history, marks or photos.
- **Without a camera:** `python capture\make_test_frame.py --product P01 --name test_frame_bad --missing J17` draws
  a fake P01 part.
- **Command line:** `.venv\Scripts\python.exe ui\run_inspection.py --image data\images\p02_0001.jpg --product P02`
  runs one inspection.

## First-time setup (another PC)

The console alone needs only Python 3.10+. Detection and training need the CV stack, in a private
`.venv` (about 5 GB; leave it out when copying the project). **Install PyTorch first, from the
PyTorch index.** Otherwise `ultralytics` pulls a CPU-only build and training ignores the GPU. `cu130`
needs an NVIDIA driver reporting CUDA 13.0 or newer in `nvidia-smi`.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cu130
```

```powershell
.venv\Scripts\python.exe -m pip install --no-cache-dir ultralytics numpy opencv-python
```

Frontend development with hot reload: run `python api\server.py` in one terminal and
`npm.cmd run dev --prefix web` in another, then open <http://localhost:3000>.

## Project layout

```
inspectra/
  config/
    products/                p01_brolaviya_tripod.json (zones), p02_mettal_stone_adapter.json (count)
    catalog.py               loads and checks product files: zones/count mode, counts, accept_confidence
    components.py            Component: category vs exact variant
    settings.py              paths, thresholds, which model a product uses
  api/
    server.py                stdlib HTTP server: all routes + the built UI
    inspector.py             runs an inspection (zones or count), NotInspected guard, simulate demo
    identify.py              the Identify tab: names what any model finds; no verdict
    camera.py                shared webcam handle: list cameras, live stream, grab a frame
    marks.py                 Mark page storage (zones or free boxes), YOLO label lines, zone-map rewrite
    store.py                 inspection history (data/history.jsonl)
    capabilities.py          Tier 0/1/2 detection
  inspection/
    engine.py                verdict logic: run_inspection (zones), run_count_inspection (count)
    report.py                text report for each mode
  detection/detector.py      YOLO wrapper
  pipeline/                  align.py (not implemented yet), roi.py (zone crops)
  training/
    build_dataset.py         a product's marks → YOLO dataset
    build_public.py          public screw sets → datasets/screws_public
    build_merged.py          all public sets, shared names → datasets/fasteners_merged
    train.py                 train a product model or a general one
  capture/                   list_cameras.py, capture_images.py, make_test_frame.py
  ui/run_inspection.py       command-line inspection
  web/
    app/                     pages: / (Console), /products, /mark, /identify, /history
    components/              Console, VerdictPanel, CountTable, ZoneOverlay, MarkView, CountMarkView, IdentifyView, …
    lib/                     typed API client and shared types
  data/
    images/                  photos: p02_ref_*, p02_0001…, capture_…, P01's ref_*
    annotations/<product>/   marks per photo
  datasets/                  built training sets + public/ downloads (not in the knowledge graph)
  models/                    trained .pt models
  runs/                      training runs: curves, weights, the backed-up first p02 model
  tests/                     65 tests, run by run_all.py
  docs/                      PLAN, ARCHITECTURE, DEVELOPER_GUIDE, Step 1 checklist
  graphify-out/              knowledge graph of the code and docs (see CLAUDE.md)
```

## Knowledge graph

The project has a [graphify](CLAUDE.md) knowledge graph in `graphify-out/`. Open
`graphify-out/graph.html` in a browser to explore it. Refresh it after code changes:

```powershell
graphify update .
```

After doc or image changes, run `/graphify --update` in Claude Code. `.graphifyignore` keeps
datasets, training runs, models and training photos out of it.

## Current status

Kept in **[PROGRESS.md](PROGRESS.md)** only, so this README doesn't drift out of date. As of
2026-11-23:
- P02 is trained and inspecting for real at 40% confidence.
- Identify uses `fasteners_merged.pt` (test mAP50 0.935) and opens in Summary view, with an audit log.
- Next: F01 photos to tell hex bolts from flange bolts (`f01.pt`), and more P02 photos.
