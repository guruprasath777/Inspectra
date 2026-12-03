# Step 1 — Component checklist (DRAFT)

> Status: **live as P01 · Brolaviya tripod**, questions still open. Written 14 Sep 2026 from three
> reference photos (`data/images/ref_0001.jpg` … `ref_0003.jpg`) of a **known-good part**
> (confirmed by the user): every point below is present and normal in all three photos, so they
> are PASS examples. The points are defined in `config/products/p01_brolaviya_tripod.json` — that
> file is the source of truth; this page explains where they came from. The brand label (J18) was
> added on request. Plan references (§3, §7, §14 …) are to [PLAN.md](PLAN.md).

## The part

A **Brolaviya scissor boom arm**: two sprung arms meeting at a top joint, a phone holder on a ball
head at the front end, and a table C-clamp at the base. Photographed flat on a grey floor, visible
face up.

![Inspection points on ref_0001.jpg](step1_component_map.jpg)

## Inspection points (visible face)

One zone per component (§7: named by location + function). Component IDs C01–C18 follow the zone
numbers. Boxes are in `ref_0001.jpg` pixels (1844 × 4096) — the real zone boxes get measured on
the fixed camera (Step 4).

| Zone | Where | Component | Category | Variant | Box (x, y, w, h) |
|---|---|---|---|---|---|
| J01 | Top joint, upper | Pivot bolt (silver, hex socket) | bolt | `bolt_A` | 1045, 1218, 60, 60 |
| J02 | Top joint, lower | Pivot bolt | bolt | `bolt_A` | 987, 1348, 60, 60 |
| J03 | Top joint, left tip | Spring anchor pin (silver) | pin | `pin_A` | 905, 1193, 55, 55 |
| J04 | Upper arm (holder side) | Tension spring, long | spring | `spring_long` | 825, 1245, 110, 800 |
| J05 | Lower arm (clamp side) | Tension spring, short | spring | `spring_short` | 1165, 2045, 140, 480 |
| J06 | Front joint, upper | Pivot bolt | bolt | `bolt_A` | 680, 2608, 60, 60 |
| J07 | Front joint, lower | Pivot bolt | bolt | `bolt_A` | 712, 2757, 60, 60 |
| J08 | Front joint, tip | Mount lock lever (black) | lever | `lock_lever` | 540, 2670, 95, 160 |
| J09 | Holder | Mounting rod with knurled collar | rod | `mount_rod` | 420, 2775, 145, 90 |
| J10 | Holder | Ball head | ball_head | `ball_head` | 290, 2790, 150, 160 |
| J11 | Holder | Ball-head lock knob (small wing) | knob | `knob_wing` | 280, 2730, 130, 90 |
| J12 | Holder | Phone clamp | clamp | `phone_clamp` | 40, 2895, 410, 300 |
| J13 | Base joint, upper | Pivot bolt | bolt | `bolt_A` | 1460, 2593, 60, 60 |
| J14 | Base joint, lower | Pivot bolt | bolt | `bolt_A` | 1372, 2750, 60, 60 |
| J15 | Table clamp, side | Rotation lock knob (lobed) | knob | `knob_lobed` | 1635, 2730, 95, 115 |
| J16 | Table clamp | Clamp screw with pad | screw | `clamp_screw` | 1445, 2835, 130, 315 |
| J17 | Table clamp, bottom | T-handle | handle | `t_handle` | 1515, 3195, 110, 240 |
| J18 | Upper arm, lower half | "Brolaviya" brand label (printed text) | label | `brolaviya_label` | 738, 2208, 72, 170 |

## What the photos tell us

- **Where §14 actually bites.** The six pivot bolts look identical, so they are one variant — a
  bolt can't be "the wrong bolt" between joints. The two springs (long vs short) and the two knobs
  (small wing vs lobed) are different parts, so those are the places a wrong-part swap can happen.
- **The part folds.** It articulates at three joints, so §3's fixed orientation only holds if a jig
  holds the arm in the same pose every time. In these three photos the pose is identical and only
  the camera moved — by up to roughly 100 px, more at the top than at the bottom, so the viewing
  angle changed as well as the position. That is exactly what Step 4's alignment has to undo, and
  why it needs perspective correction rather than a simple shift.
- **The fasteners are small.** A bolt head is about 40 px across in these photos. Framing the whole
  arm on a 1920 × 1080 camera would shrink it to about 19 px — too small to detect reliably. Rotating
  the arm 90° on the jig (or turning the camera) gets about 26 px; a 4K camera about 38 px. This
  feeds §13 (crop zones before detection) and §18 (camera choice).
- **Black on black.** Both springs are black against black bars, and the coils barely show. With
  flat lighting they are the hardest items to confirm, so they need angled lighting (§18).
- **The brand label is the easiest point to see.** Light print on a black bar has the highest
  contrast on the part. It also runs along the arm at a slant, so a detector has to learn it at
  that angle.
- **One face only.** Anything on the hidden face — nuts behind the pivot bolts, if there are any —
  can't be checked with one camera.
- **The grey mark on the lower arm is normal.** It sits around (1215, 1735) in all three photos,
  and the part is known-good, so the damage check (Step 10) must not flag it.
- **These photos are the first real test.** Once detection runs, all three must come back PASS;
  any REJECT on them is a false rejection (§17).

## Making defective examples

The plan starts from mostly good images plus some defective ones, real where possible (§11). Several
parts on this stand look like they come off without taking the arm apart. Photographing the same
stand with one of them removed at a time gives real "missing" examples for those zones — only where
the part comes off safely:

| Remove | Zone that should report MISSING |
|---|---|
| T-handle | J17 |
| Phone clamp | J12 |
| Ball-head lock knob | J11 |
| Rotation lock knob | J15 |
| One spring, unhooked | J04 or J05 |

## Questions still open

1. Are all 18 points inspection-critical? For example, is the phone holder (J09–J12) part of the
   assembly the supplier delivers, or added later?
2. Are the six pivot bolts the same part, and is there a nut behind each one?
3. What camera and resolution will the fixed rig use?
