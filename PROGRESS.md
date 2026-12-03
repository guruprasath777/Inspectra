# Inspectra — Progress

> **The living tracker. Read it first when you pick the project up, and update it before you stop.**
> [README.md](README.md) explains how the system works and how to run it. [docs/PLAN.md](docs/PLAN.md)
> is the agreed plan, and "Step N" below means its §19 step N. This file records where the work
> stands, what was decided and why, and what happens next.

**Last updated:** 2026-11-24 · **Tests:** 70 pass (`python tests/run_all.py`) · **Focus:** Identify for loose fasteners (F01) · P02 adapter on hold for photos · P01 tripod parked

---

## Where we are

**Current focus (23 Nov, late): the Identify tab, for loose parts on a table.** The user wants to
name three parts: a **hex nut**, a plain **hex bolt** and a **hex flange bolt**. The old
`fasteners.pt` is too weak: it was trained only on 300 synthetic renders. On the user's photo
(`data/images/f01_ref_0001.jpg`) it called the brass nut "flat_washer" and boxed only the bolt
heads. So:
- **F01 · Loose fasteners (Identify)** is a new count product (`config/products/f01_loose_fasteners.json`),
  used only for marking. Its classes are `hex_nut`, `hex_bolt` and `flange_bolt`. Its model will be
  `models/f01.pt`, which Identify lists.
- **Suggest boxes** (a ✨ button on the Mark page, `GET /api/marks/<photo>/suggest`) fills in the boxes
  that `models/f01.pt` finds. They stay unsaved until the user fixes and saves them.
- `training/build_merged.py` unpacks Roboflow zips from `datasets/public/downloads/` and skips
  photos that two sets share. With `--classes` it keeps only chosen classes, and with `--skip` it
  leaves out sources.
- The YOLO11s base weights are in `models/weights/yolo11s.pt`, and `train.py` finds them there.

**Done (24 Nov):** `models/fasteners_merged.pt` is trained (test mAP50 0.935), is Identify's default model, and the user confirmed it works on their setup. **Waiting on the user:** about 150 photos of the three parts, so that `f01.pt` can tell hex bolts from flange bolts (see Next actions).

### P02 (on hold for photos)

**P02 · Mettal Stone 7296 plug adapter** (since 23 Nov). The check is the four screws
on the back plate. It is a **count product**: handheld phone photos in any pose, with a verdict by count
("3 of 4 screws"). There is no fixture and no zone map. Count mode is built and tested from end to end,
from the catalogue and engine to the Mark page, the Console and the training scripts.

**A first model exists, and it needs more data.** `models/p02.pt` was fine-tuned from
`screws_public.pt` on 34 marked photos. P02 accepts a screw at ≥ 0.40 confidence. At that setting it
counts 25 of 34 photos right and passes **no** part with a missing screw. All 9 errors are good parts
rejected: it finds 2–3 screws, not 4. The 3rd and 4th screws score about the same as false alarms, so
no threshold fixes this. The fix is more marked photos. Only 5 photos were in the test split, so the
numbers are thin.

P01 · Brolaviya tripod is parked as a zones product. All of its code still works.

---

## Next actions

### Identify (F01): user
- [x] Downloaded the 4 Roboflow sets (23 Nov). They are merged and trained on.
- [x] Restarted the console and checked `fasteners_merged.pt` on the real camera setup: "it's giving
      accurately" (24 Nov).
- [ ] Take **about 150 photos** of the three parts on a table with Console → Live (product **F01**)
      → **Space**. They are saved as `f01_0001.jpg` onwards. Vary the background, lighting, angle,
      distance and which parts are in the frame (1–5 of each). Include a few photos with other
      objects or no parts at all.
- [ ] Mark the first ~30 by hand on the Mark page (product F01). Box each **whole** part, shank
      included.

### Identify (F01): Claude
- [x] Merged pre-training is done: `models/fasteners_merged.pt`, YOLO11s at 640 px, with
      held-out test mAP50 **0.935** (see the session log, 24 Nov).
- [ ] Once ~30 F01 photos are marked: `build_dataset.py --product F01 --exclude f01_ref_`, then
      `train.py --product F01 --base fasteners_merged.pt --imgsz 640 --batch 8 --workers 0`. With
      ~30 photos this should take minutes. After that the user can use **Suggest boxes** for the rest, and the model is
      retrained as more photos are marked.
- [ ] Measure per-class precision and recall on F01's held-out test photos. Check especially
      hex_bolt vs flange_bolt mix-ups.

### P02: user (these block the next P02 model)
- [ ] **Restart the console** if it's still running the old code:
      `E:\inspectra\inspectra\.venv\Scripts\python.exe E:\inspectra\inspectra\api\server.py`
- [ ] Take **about 300 more photos of the back plate** with Live → **Capture for training** (or
      **Space**), which saves `p02_0029.jpg` onwards. Vary the angle, distance, lighting, background and
      hand position.
      - About **⅔ complete:** all 4 screws in. This is where the model is weakest.
      - About **⅓ with screws missing:** take out 1, 2 or all 4, a different one each time.
      - A few of the **front face**, which has no screws visible.
      - **Keep loose screws out of the frame.** Every visible screw is counted (see the 23 Nov decision).
- [ ] Mark every new photo on the **Mark** page: drag a box around **every screw you can see**. A
      screw that isn't in the picture gets no box.
- [ ] Three older captures are still unmarked: `capture_20261123_123633.jpg`, `_141841.jpg` and
      `_143911.jpg`. So is `p02_ref_0002.jpg` (taken apart, 4 loose screws, so 4 boxes). Mark them or
      leave them out.

### P02: Claude (once the new photos are marked)
- [ ] Rebuild and retrain: `training/build_dataset.py --product P02 --exclude p02_ref_`, then
      `training/train.py --product P02 --base screws_public.pt --imgsz 1280 --batch 4 --workers 0`.
      Keep the current `models/p02.pt` as `runs/p02_v2_from_screws_public.pt` first.
- [ ] Re-run the threshold sweep through the console path and re-check P02's `accept_confidence`
      (now 0.40).
- [ ] **§17 metrics** on the held-out test photos, especially the **defect escape rate** (missing
      screws reported as PASS).

### Open questions and pending decisions
**P02:** none open.

**Parked with P01** (only matter if the tripod comes back):
1. **Step 1:** are all 18 points inspection-critical? Is the phone holder (J09–J12) delivered with
   the assembly? ([checklist](docs/STEP1_COMPONENT_CHECKLIST.md))
2. **Step 1:** are the six pivot bolts one part, with a nut behind each?
3. **Step 1:** which webcam model and resolution? Bolt heads come out at about 19 px on a 1080p
   full-arm frame (§13/§18).
4. **Rename the two defect photos?** In this project `ref_` means known-good, but `ref_0004`/`0005`
   are defects (the user confirmed them as defective on 14 Sep).

**Housekeeping:**

5. **Old history records:** remove the four fake PASS records from before the fix (records 19, 20, 21
   and 27 in `data/history.jsonl`)?
6. `E:\inspectra` (the folder above the project) still holds a stray copy of the original scaffold,
   spilled there on 14 Sep at 13:06. `E:\inspectra\inspectra.zip` is a snapshot from 14 Sep 12:57,
   long out of date. Clean up and rebuild the zip?

---

## Plan steps

The steps below were written for P01, the zones product. For **P02** the state is: dataset 34 marked
photos (Step 6, needs ~300 more) · marking tool done (Step 7) · first model trained (Step 8) · count
verdicts done (Steps 9 and 11) · only a 5-photo test split, so no real §17 metrics yet (Step 12).

| Step | Status | Where it stands |
|---|---|---|
| 1 · Define components | DRAFT | P01: 18 components in `config/products/p01_brolaviya_tripod.json`; 3 open questions |
| 2 · Expected assembly | DRAFT | 18 zones, one component each. Boxes measured on the phone photo `ref_0001`; re-measure on the webcam with the Mark page's zone-map button |
| 3 · Test existing models | NOT STARTED | Only the COCO `yolov8n.pt` is configured, and it knows none of the parts, so the console refuses it. Fine-tuning (Step 8) is the chosen route |
| 4 · OpenCV pipeline | PARTIAL | ROI cropping works and has run (14 Sep smoke test); `align_part()` is a no-op |
| 5 · Evaluate YOLO on ROIs | PARTIAL | The console's crop → YOLO path ran on `ref_0005` with an untrained model; `ui/run_inspection.py` has never run |
| 6 · Collect dataset | **BLOCKED** | Waiting for the webcam. There are only 5 phone photos (3 good, 2 defective) and 2 synthetic frames |
| 7 · Annotate | TOOL READY | Mark page built and tested; 0 photos marked |
| 8 · Fine-tune | NOT STARTED | P01 has no model. The dataset builder and `train.py` exist and work (used for P02) |
| 9 · Inspection logic | **DONE** | `inspection/engine.py`: variant matching (§14), unit-tested |
| 10 · Damage detection | NOT STARTED | No defect class and no anomaly stage (§15) |
| 11 · Interface | **DONE** | Console, Products, Mark and History pages; the NOT inspected guards |
| 12 · Validate on unseen | NOT STARTED | No split and no §17 metrics |

---

## Decisions

Newest first. Don't reopen these without a new reason.

| Date | Decision | Why |
|---|---|---|
| 23 Nov | **Identify gets its own trained model for three loose parts: `hex_nut`, `hex_bolt`, `flange_bolt`.** They are marked as count product F01, and the model is pre-trained on merged public data (Roboflow plus the existing sets), then fine-tuned on the user's photos. The base is **YOLO11s**, not yolov8n. Non-commercial data is allowed (internal/research use) | User's picks: loose parts on a table, internal use, Roboflow downloads. `fasteners.pt` (synthetic only) failed on a real photo. Public sets don't separate flange bolts from hex bolts, so the user's own photos are essential |
| 23 Nov | **P02 · Mettal Stone 7296 plug adapter replaces P01 as the active product.** It is a count product: four screws on the back plate, one detector class `screw`, handheld photos in any pose. Count mode is added *next to* zones mode (`"mode": "count"` in the product file), so P01 still loads and works | User's pick. The screws are identical, so a count is enough, and it needs no jig. Keeping both modes means nothing about P01 had to be thrown away |
| 23 Nov | **Each product gets its own model**, at `models/<product>.pt` (e.g. `models/p02.pt`). Falls back to `models/inspectra_yolo.pt`, then to the pretrained model | Training P02 must not change what P01 is checked with, and the reverse |
| 23 Nov | **P02 accepts a screw at ≥ 40% confidence**, not the global 50%. It's set by the new optional per-product `accept_confidence` in the product file. P01 and anything without the field keep `settings.MIN_ACCEPT_CONFIDENCE` | User's pick, based on a threshold sweep of the fine-tuned `p02.pt` on the 34 marked photos. At 0.40: counts right on 25/34, 0 missing-screw parts passed, 5 good parts rejected. At 0.35 one defect passes, so 0.40 is the lowest safe value. Only 9 photos were unseen in training; re-check after more photos |
| 23 Nov | **No zero-shot detector for verdicts. P02 needs its own trained model.** I tested YOLO-World (`yolov8s-worldv2`, and `l`) with the prompts "screw", "screw head", "phillips screw", "bolt", "rivet" and others on `p02_ref_0001`/`0002` and a 1920 × 1080 webcam frame. "screw" found nothing at ≥ 5%. At 1–16% a generic prompt ("small round metal button") boxed all 4 screws, but also the 2 plug pins and the earth symbol, and a pin outscored every screw. The large model found less | No confidence level separates screws from pins, so its counts would be wrong both ways. The small model and its CLIP text model are kept in `models/` (≈ 360 MB) in case it's worth using for box suggestions later |
| 23 Nov | **Box every visible screw, loose ones included.** The detector learns "screw", not "fitted screw", so a loose screw in frame is counted. Operators keep loose screws out of the frame instead | User's pick over boxing fitted screws only. Simpler marking and a simpler class. The cost: a part that is taken apart, with its 4 screws lying beside it, comes back 4 of 4 PASS (see Known gaps) |
| 23 Nov | **Too many is a failure (EXTRA).** Fewer than expected is MISSING, or LOW_CONFIDENCE when faint detections would make up the gap | A fifth "screw" usually means a double detection or a loose screw, and either one deserves a second look |
| 24 Sep | **No fixture.** Handheld phone camera, part in any pose; a missing part is reported by COUNT ("5 of 6 bolts"), not by zone. Replaces §3 fixed orientation. **P01 is being replaced by a different object (not yet named). Project on hold until the user describes it** | User's direction. Proposed rebuild: count-based engine, full-frame YOLO with detection boxes shown, free-form Mark page, phone upload as the main input, 300–500 photos. Still open: 2 photos per part (front + back, max count per part) vs 1 photo |
| 14 Sep | Labelling happens on a **Mark page in the console**, not in Label Studio or Roboflow. The per-photo marks JSON is the source of truth, and YOLO labels are generated from it | User's pick. Boxes start from the zone map, so with a fixed camera each photo mostly needs a glance. No extra install, part names always match the product file, and nothing is uploaded |
| 14 Sep | The CV stack lives in the project's **`.venv`**. Install PyTorch first, from the PyTorch cu130 index | Keeps the system Python bare, so Tier 0 still starts anywhere. `ultralytics` on its own would pull a CPU-only PyTorch |
| 14 Sep | **Train our own YOLO model** (Steps 6–8) | User's pick over Claude-vision checking and comparing against a known-good photo. Works offline and is fast on the line |
| 14 Sep | **Camera: USB webcam** | User's pick. Live mode and the capture tool can use it directly |
| 14 Sep | **A real photo is never given a made-up verdict.** It is refused as NOT inspected when the image libraries are missing, there is no detector, or the model knows none of the product's parts | The user got PASS on photos 4 and 5, which have parts missing, because simulated detections ignore the photo |
| 14 Sep | Products live in `config/products/*.json`. P01 Brolaviya tripod replaced the placeholder C01–C08/J1–J6; the brand label became J18 | The real part, plus the user asked for the printed label to be checked |
| 12 Sep | A stdlib HTTP API that runs in tiers (0 = bare Python, 1 = + OpenCV, 2 = + YOLO) | Zero-install start. Don't rewrite it on FastAPI |

---

## Facts worth keeping

**Environment (this PC)**

| | |
|---|---|
| System Python | 3.13.14 (Microsoft Store), **nothing installed**, so the console runs at Tier 0 |
| `.venv` | torch 2.14.0+cu130 · torchvision 0.29.0 · ultralytics 8.4.152 · opencv-python 5.0.0 · numpy 2.5.2 (~5 GB, leave it out of copies) |
| GPU | NVIDIA RTX 2050 laptop GPU, 4 GB, driver 595.79 (CUDA 13.2); YOLO predicts on `cuda:0` |
| Node | v22.17.0, npm 11.10.0; call `npm.cmd` in PowerShell (`npm.ps1` is blocked) |
| Disk | C: ~19.6 GB free (keep pip's cache off it) · E: ~160 GB free |
| Cameras (OpenCV index) | **0** Iriun Webcam (phone as webcam; 1920 × 1080; shows a placeholder until the phone app runs) · **2** virtual camera, probably Smart Connect (1280 × 720) · **4** 640 × 480, probably the built-in USB2.0 HD UVC webcam (not opened to check). Pick one in the Console's Live panel |

**Photos in `data/images`**

| File | What it is |
|---|---|
| `ref_0001.jpg`–`ref_0003.jpg` | Known-good stand, handheld phone shots at 1844 × 4096. PASS ground truth, but off-rig, so keep them out of training. The grey mark on the lower arm is normal |
| `ref_0004.jpeg` | **Defective:** short spring J05 missing (its anchor pin is still there) |
| `ref_0005.jpg` | **Defective:** phone clamp J12 and lobed knob J15 missing |
| `test_frame_good.png`, `test_frame_bad.png` | Synthetic 1920 × 1080 frames from `capture/make_test_frame.py` |
| `p02_ref_0001.jpg` | P02 reference shot, all 4 screws. Marked, kept out of training |
| `p02_ref_0002.jpg` | P02 taken apart, 4 loose screws beside it. Not marked |
| `p02_0001.jpg`–`p02_0028.jpg` | P02 training photos, all marked |
| `capture_20261123_*.jpg` (8) | Early P02 webcam captures; 5 marked and used in training, 3 unmarked |

**Detector classes for P01 (13, in label-id order):** `bolt_A`, `pin_A`, `spring_long`, `spring_short`,
`lock_lever`, `mount_rod`, `ball_head`, `knob_wing`, `phone_clamp`, `knob_lobed`, `clamp_screw`,
`t_handle`, `brolaviya_label`

**Where things are written**
- Marks: `data/annotations/<product>/<photo name>.json`, one zone per line.
- History: `data/history.jsonl`.
- Zone-map rewrites: the product JSON, with the previous version kept in `config/products/previous/`.

---

## Known gaps and risks

- **P02: loose screws are counted.** This is by decision (23 Nov): every visible screw is boxed, so
  loose screws count. A disassembled part photographed with its 4 screws beside it, like
  `p02_ref_0002.jpg`, comes back **PASS**. The safeguard is procedural: no loose screws in frame. If
  this escapes in practice, there are two fixes. One is to re-mark with fitted screws only, or add a
  `loose_screw` class. The other is to require each screw to sit inside the back plate's outline.
- **P02: one side only.** The screws are only visible on the back plate. A photo of the front face
  comes back as 0 of 4, which is MISSING. Operators must photograph the back.
- **The Mark page lists every photo in `data/images`**, from every product. Name P02 photos `p02_…` so
  they're easy to find.

- **The stand folds at three joints.** Fixed orientation only holds with a jig, and `align_part()`
  does nothing yet.
- **Small parts.** Bolt heads are ~19 px on a 1080p full-arm frame. Rotate the arm 90° (~26 px) or
  use a 4K camera (~38 px) if detection struggles.
- **Hidden face.** Anything on the hidden face, such as nuts behind the bolts, can't be checked with
  one camera.
- **Detection boxes aren't shown for zones products.** For P01 the console draws zone boxes, not the
  boxes the detector found. Count products (P02) do show numbered detection boxes.
- **Stale description.** After a zone-map rewrite, P01's description still names `ref_0001.jpg` as the
  measuring photo.
- **Untested capture tools.** `capture/capture_images.py` and `capture/list_cameras.py` have never run.

---

## How to check work

- **Tests:** `python tests/run_all.py`, and also with `.venv\Scripts\python.exe` after touching
  detection code.
- **Web UI:** `npm.cmd run typecheck --prefix web`, then `npm.cmd run build --prefix web`. The server
  serves `web/out`.
- **Browser checks:** robocopy the project (without `.venv`, `node_modules`, `.next`, `__pycache__`) to a
  scratch folder and run *that* server on another port. That way test clicks don't write to the real
  history, marks or product files.
- **Paths for the user:** the terminal opens in `E:\inspectra`, the folder above the project, so give
  the user full paths.

---

## Session log

Newest first. Add an entry at the end of every session: what changed, what was verified, and what is
left hanging.

### 2026-11-24: merged fastener model trained
- **`models/fasteners_merged.pt`**: YOLO11s, 640 px, 60 epochs in about 2 h 40 min (22:05 to 00:42)
  on the RTX 2050, using 2.2 GB.
  - **Held-out test (341 photos): mAP50 0.935, precision 0.938, recall 0.856.**
  - Per class (P / R / mAP50): washer 0.96 / 0.94 / 0.98 · nut 0.94 / 0.93 / 0.97 · bolt
    0.95 / 0.86 / 0.95 · screw 0.91 / 0.79 / 0.89 · wing_nut 0.93 / 0.77 / 0.88 (only 34 boxes).
- **On the user's photo (`f01_ref_0001.jpg`):** nut 0.89, bolt 0.84 and bolt 0.82, all with
  whole-part boxes, so all three are right. The old model said "flat_washer" for the nut.
- **Now Identify's default model.** The page prefers `f01.pt`, then `fasteners_merged.pt`. The old
  synthetic-only `fasteners.pt` was moved to `runs/fasteners_v1_synthetic.pt`.
- **Caveats:** the test photos come from the same public sets, so there is no measured score on the
  user's own camera yet. The model also only knows "bolt": telling hex bolts from flange bolts needs
  F01 photos.
- **User check:** after the console restart, the user tried it on their own setup and confirmed
  "it's giving accurately". This is a spot check, not a measured score; F01's held-out photos will
  give one.
- **Housekeeping:** the scratch copy for browser checks (port 8011) lives in the session scratchpad.
  Its launch entry `inspectra-scratch` was added to `E:\inspectra\.claude\launch.json`, next to the
  real `inspectra` server on :8000.

### 2026-11-23 (night): Identify summary view, and training on the merged Roboflow data
- **Director's request:** no boxes by default. The Identify tab now opens in **Summary**, which shows
  a big sentence like "1 nut and 2 bolts found" and a large count per part. **Boxes** keeps the old
  view. The toggle sits above the frame and is remembered in the browser (`IdentifyView.tsx`).
  Browser-checked on a scratch copy.
- **Roboflow sets merged.** The 4 zips were saved in `datasets/public/` and moved into `downloads/`.
  `build_merged.py` now skips photos that have an unmappable label, or no labels at all.
  Fastener Object Detection had 885 "undefined" photos and 910 unlabelled ones that clearly show
  screws. The assembly sets were left out with `--skip fraunhofer,zenodo_screw`. The result,
  `datasets/fasteners_merged/`, has 4,339 photos: 3,542 train, 456 val, 341 test.
- **Identify audit log** (`api/identify_log.py`, `data/identify_log.jsonl`, `GET /api/identify/log`): every result is logged with its time, summary sentence, counts, source and model. Auto mode logs only when the result changes. It is shown as a Log card on the Identify page, and the app has no way to clear it. Tests: `test_identify_log.py`. Browser-checked on a scratch copy: two presses gave two lines, and they were still there after a reload. The epoch ~10 checkpoint said "2 bolts and 1 nut found" on the user's photo, which is right.
- **Training:** YOLO11s at 640 px, batch 8, 60 epochs, about 2.7 min per epoch, started 22:05. The
  log is `runs/fasteners_merged_train.log`, and the model goes to `models/fasteners_merged.pt`. At
  epoch 3 (val mAP50 0.68) it named the user's nut correctly. It called the yellow hex bolt "screw"
  and missed the flange bolt.

### 2026-11-23 (late): Identify for loose fasteners
- **New focus:** Identify for a hex nut, a hex bolt and a flange bolt. Baseline on the user's photo:
  `fasteners.pt` called the nut "flat_washer" and boxed only the bolt heads. `screws_public.pt`
  found nothing.
- **Added:**
  - product F01, with the user's photo as `f01_ref_0001.jpg`
  - `marks.suggest()` and `GET /api/marks/<photo>/suggest`, plus a Suggest boxes button in
    `CountMarkView`
  - `build_merged.py`: zip unpacking (with a `.unpacked` ledger), dedupe by Roboflow's original
    name, and `--classes` / `--skip`
  - `train.py` looks for base weights in `models/weights/`; `yolo11s.pt` was downloaded there
  - Identify's description for `f01.pt`
- **Fixed:** `build_merged.py` wrote the full class list into `data.yaml` even after filtering. The new
  test caught it.
- **Verified:**
  - 65 tests pass under both Pythons (new: `test_build_merged.py`, plus 2 suggest tests in
    `test_marks.py`)
  - Web type check and build pass
  - Browser check on a scratch copy at :8011: F01 shows its 3 classes, and Suggest boxes filled in 3
    unsaved boxes from a stand-in `f01.pt`, with no console errors. Nothing was saved.
- **Not done:** no F01 or merged model has been trained, because it waits on Roboflow downloads and
  photos. The real console server isn't running; restart it to get F01 and the new button.

### 2026-11-23 (later, new session)
- **PROGRESS.md tidied, no code touched.** "Where we are" and "Next actions" still said no P02
  photos existed; they now reflect the trained `p02.pt` and the need for more photos. The P01 open
  questions are marked parked, and the P02 photos are listed under Facts. The test count in the
  header was 51; it is 60 (checked with `python tests/run_all.py`).
- **Knowledge graph refreshed** with `/graphify --update`: 912 nodes, 67 communities, health OK.

### 2026-11-23
- **Docs and tooling.** Added `docs/DEVELOPER_GUIDE.md`, including §6.1, the product schema impact map.
  Built the graphify knowledge graph in `graphify-out/` and set it up for future sessions (CLAUDE.md
  and the `.claude/settings.json` hooks).
- **New product: P02 · Mettal Stone 7296 plug adapter**, from the user's two photos
  (`data/images/p02_ref_0001.jpg`, `p02_ref_0002.jpg`). It counts four back-plate screws.
- **Count mode, end to end.**
  - `config/catalog.py`: `mode`, `counts`, and the `Count` class.
  - `inspection/engine.py`: `run_count_inspection`, which returns PASS, MISSING, LOW_CONFIDENCE or EXTRA.
  - `inspection/report.py`: `format_count_report`.
  - `api/inspector.py`: whole-frame detection, a simulate demo for count products, and a detector per product.
  - `api/marks.py`: free boxes for count products.
  - `api/store.py`: count failures in the history stats.
  - The CLI handles count products.
- **Web.** New: `CountTable`, `CountReference` and `CountMarkView`. Changed:
  - Console: count verdicts and numbered detection boxes.
  - Products: count products show their count checklist.
  - History: count failures, plus the new EXTRA status.
  - Mark page: drawing boxes (`MarkCanvas` gained a draw mode) and a route that picks the view by mode.
- **Training.** `training/build_dataset.py` uses a stable hashed 70/15/15 split and writes
  `split.json`. `training/train.py` copies its result to `models/<product>.pt`, and finds `yolov8n.pt`
  locally.
- **Verified.**
  - 51 tests pass under both system Python and `.venv`.
  - Web type check and build pass.
  - Browser check on a scratch copy at :8011: a P02 simulated REJECT ("found 3 of 4"), drawing and
    saving two boxes on the Mark page, and the marks file on disk. No console errors.
- **Not verified:** training has never run, because there are no marked P02 photos yet.
- **First P02 model trained.** It is `models/p02.pt`: yolov8n at 1280 px, 100 epochs, about 5 minutes on the RTX 2050. The data was 34 marked photos (18 complete, 16 with screws missing), split 25 train, 3 val, 5 test, with `p02_ref_0001` held out. Ultralytics' own test scores were mAP50 0.97, precision 0.93 and recall 0.92. **But the console's count verdict is wrong on 15 of 34 photos.** Every error is a good part rejected (it finds 2–3 screws, not 4). **No missing screw passed.** The 3rd and 4th screws score only 0.24–0.39, about the same as false alarms (0.14–0.36), so lowering the threshold won't fix it. The fix is more data. `train.py` gained `--workers` (default 0 on Windows), because 7 data-loader processes ran out of paging file (error 1455).
- **Public datasets and the Identify tab.**
  - **Datasets.** Downloaded two CC-BY-4.0 screw sets into `datasets/public/`: Zenodo 19689558 (328 photos) and Fraunhofer, Zenodo 17173803 (821 photos). Also downloaded the free QM synthetic fastener sample (300 renders, **CC-BY-NC-SA, non-commercial**). Rejected: WEEE and Cross-Recessed (no licence), PCBA (not public, defect labels), MVTec (non-commercial), and the Roboflow sets (need an account).
  - **Tooling.** `training/build_public.py` merges the screw sets into `datasets/screws_public/` (1,149 photos; classes screw and screw_hole). `train.py` gained `--dataset`/`--name` for general models. `.graphifyignore` keeps bulk data out of the graph.
  - **New models.**
    - `screws_public.pt`: public test set P 0.90, R 0.82, mAP50 0.91. **On the adapter it found only 13 of 99 screws** at ≥ 0.5, because the public photos are dark metal and mostly grayscale.
    - `fasteners.pt`: synthetic val mAP50 0.75 (washers 0.93, wing nuts 0.88, bolts 0.55). It calls round features on the adapter "flat_washer", so real parts are untested.
    - **P02 fine-tuned from `screws_public.pt`.** Now `models/p02.pt`; the old one is in `runs/p02_v1_from_yolov8n.pt`. At accept ≥ 0.5 it counts 11/34 right. **At ≥ 0.40 it counts 25/34 right with 0 escapes** (6/9 on unseen photos, 0 escapes); at 0.35 one defect passes. P02 now accepts at 0.40 (see Decisions); checked through the console path: 25/34 counts right, 0 escapes.
  - **Identify tab** (`/identify`, `api/identify.py`): pick any model in `models/`; camera with Auto, upload or stored photo; named boxes and per-class counts; nothing saved. Tested in the browser.
  - **Windows memory:** with 7.7 GB of RAM, `--workers 2` on 1920 px photos crashed a DataLoader worker. Use `--workers 0`.
- **Capture for training.** Live mode has a new button (or press Space) that saves the frame as `<product>_0001.jpg`, `_0002.jpg` and so on, with no inspection and no error. It uses `numbered: true, inspect: false` on `/api/camera/capture`. Tested in `test_training_capture.py`; no photo was taken in the browser.
- **Camera picker.** The Live panel now has a camera menu, using `GET /api/cameras`, and capture uses the picked camera. Fixed two bugs: an old stream could close a newly opened camera, and the camera scan raced the stream. Checked in the browser: 3 cameras found, cameras 0 and 2 both stream, and switching works.

### 2026-09-24
- **Direction change, no code touched.** The user wants inspection without a fixture: handheld phone, any pose, count is enough. Proposed the rebuild (see Decisions). The user then said a different object will replace the Brolaviya tripod and put the project **on hold** until they send its details.
- **Left hanging:** the new object; the 1-photo vs 2-photo question; the fixed-camera next actions above (webcam mount, jig, 150 webcam photos) are likely obsolete.

### 2026-09-14
- **Product catalogue.** P01 · Brolaviya tripod (18 zones, including the brand label J18) replaced the
  placeholders. Added the Step 1 checklist and component map, and a Products page.
- **Defect photos.** The user added `ref_0004` and `ref_0005` and asked why they PASSED. At Tier 0 the
  photo was never read, so detections were simulated and passed ~60% of the time.
- **Fixed the fake verdicts.** `NotInspected` in `api/inspector.py` covers three cases: no image
  libraries, no detector, or a model that knows none of the product's parts. Server returns 503 with
  a clear message, and there are tests.
- **Direction set.** The user chose to train our own YOLO model, with a USB webcam (not connected yet).
- **Installed the CV stack in `.venv`.** The GPU is verified, and align/crop/detect ran for the first
  time, on `ref_0005` with an untrained model.
- **README.** Setup section rewritten with the real install and start commands.
- **Built the Mark page.** `api/marks.py`, `web/components/MarkCanvas.tsx`, `MarkView.tsx`, plus the
  zone-map rewrite. Browser-tested on a scratch copy: drag, Missing, Ctrl+S, Save & next, file on
  disk, and the zone-map rewrite through the API. The confirm dialog wasn't clicked in the test.
- **Tests:** 22 → 32.
- **Left hanging:** the user's server needs a restart; waiting on the webcam and photos; open
  questions 1–6.

### 2026-09-12
- **Operator console.** `api/` (stdlib HTTP server, capability tiers) and `web/` (Next.js 15 static
  export) added.

### 2026-09-11
- **Scaffold.** Rule engine, pipeline stubs, capture tools and `docs/PLAN.md`.
