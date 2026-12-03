> Agreed project plan, saved from the planning discussion on 14 Sep 2026. Step numbers and
> section references in the README and in code comments (Step 1–12, Section 3, §14, §17, …) refer
> to this document.

# Project: Inspectra

### **AI-Powered Visual Inspection & Component Verification System**

---

## 1. Problem Statement

During manufacturing and assembly, suppliers may deliver parts that are:

* Missing one or more components
* Assembled with the wrong component
* Damaged or deformed
* Missing small fasteners such as nuts, screws, bolts, pins, springs, washers, etc.

Currently, these issues may be identified through manual inspection, which can be:

* Time-consuming
* Inconsistent
* Dependent on operator experience
* Difficult when components are small or visually similar

### Proposed solution

Develop a **computer-vision-based automated inspection system** that captures an image of a manufactured/assembled part and verifies whether all the required components are present at their expected locations.

The system should eventually be able to report:

> **PASS** — all required components are present and appear normal.

or

> **FAIL — Right-side nut missing**

or

> **FAIL — Wrong screw detected at Joint 3**

or

> **FAIL — Component damaged at lower-left joint**

---

# 2. Example Part

The part we discussed is a mechanical assembly containing multiple components.

There are many visually similar components in the same assembly:

* Different screws
* Nuts
* Bolts
* Pins
* Springs
* Washers
* Other mechanical fasteners/components

This is important because the objective isn't simply:

> "Find a screw."

It is:

> **"Verify that the correct component exists at the correct location."**

For example:

```text
Expected:

J1 → Screw A
J2 → Screw A
J3 → Nut B
J4 → Nut C
J5 → Spring A
J6 → Pin A
```

The system should determine whether those components are actually present.

---

# 3. Major Advantage — Fixed Orientation

You mentioned that the part will always have a **fixed orientation**.

This is a major advantage.

Instead of asking an AI model to understand the entire assembly from arbitrary viewpoints, we can define **fixed inspection zones**.

For example:

```text
                    ┌─────────┐
                    │ J1   J2 │
                    └─────────┘
                       /   \
                      /     \
                    J3       J4
                    │         │
                    │         │
                   J5         J6
                     \       /
                      \     /
                       BASE
```

Each location has a predefined expected component.

---

# 4. Overall System Architecture

The proposed system is:

```text
                 CAMERA
                    │
                    ▼
             IMAGE CAPTURE
                    │
                    ▼
          ┌──────────────────┐
          │ OpenCV Processing│
          │                  │
          │ • Alignment      │
          │ • Cropping       │
          │ • Preprocessing  │
          └────────┬─────────┘
                   │
                   ▼
            INSPECTION ROIs
                   │
                   ▼
            YOLO / AI MODEL
                   │
          ┌────────┴────────┐
          │                 │
      Component          Defect
      Detection         Detection
          │                 │
          └────────┬────────┘
                   ▼
            INSPECTION LOGIC
                   │
                   ▼
        Expected vs Detected
                   │
             ┌─────┴─────┐
             ▼           ▼
          PASS ✅      FAIL ❌
                         │
                         ▼
                Defect Information
```

---

# 5. Why OpenCV + YOLO?

We aren't choosing between OpenCV and YOLO.

They can perform **different jobs**.

## OpenCV

OpenCV can handle:

* Image preprocessing
* Part localization
* Alignment
* Perspective correction
* ROI extraction
* Image normalization
* Basic image comparison

For example:

```text
Camera image
      ↓
OpenCV
      ↓
Find/align part
      ↓
Crop inspection areas
```

---

## YOLO

YOLO handles the **AI-based object detection**.

For example:

```text
Image
 ↓
YOLO
 ↓
┌─────────────────────┐
│ Nut       96%       │
│ Screw     94%       │
│ Bolt      92%       │
│ Spring    91%       │
│ Pin       95%       │
└─────────────────────┘
```

Then our own inspection logic determines whether those detections satisfy the expected assembly.

---

# 6. Important Concept: Detection vs Inspection

This is one of the most important parts of the project.

### YOLO's job

> **"What components can I see?"**

### Our inspection system's job

> **"Are all the components that should be there actually present, and are they in the correct locations?"**

Example:

```text
EXPECTED

J1 → Screw A
J2 → Nut B
J3 → Spring A
J4 → Pin A
```

YOLO detects:

```text
J1 → Screw A     ✅
J2 → Nothing     ❌
J3 → Spring A    ✅
J4 → Pin A       ✅
```

Our rule engine produces:

```text
FINAL RESULT: ❌ FAIL

Reason:
Nut B missing at J2
```

---

# 7. Component Naming

We should create a proper **component/inspection checklist** before training.

Instead of simply:

```text
Screw
Nut
Spring
```

we should identify components according to their **location and function**.

For example:

```text
C01 → Top-left joint screw
C02 → Top-right joint screw
C03 → Left joint nut
C04 → Right joint nut
C05 → Left spring
C06 → Right spring
C07 → Lower-left pin
C08 → Lower-right pin
```

This lets us map:

```text
Physical component
       ↓
Inspection zone
       ↓
AI detection
       ↓
Expected component
       ↓
PASS / FAIL
```

---

# 8. Initial AI Approach

We discussed **not immediately collecting hundreds of images and training from scratch**.

Instead, our first step should be:

### Test existing industrial datasets/models.

There are publicly available datasets/models for things such as:

* Nuts
* Bolts
* Screws
* Springs
* Other industrial components

The idea is:

```text
Existing pretrained model
          ↓
Test on our actual part image
          ↓
Evaluate detections
          ↓
Does it work?
    /           \
  YES            NO
   ↓              ↓
Fine-tune       Train/fine-tune
on our data     more extensively
```

This is called **transfer learning/fine-tuning** when we adapt an existing model to our specific components.

---

# 9. Important Point About YOLO and Images

We **do need images** if we're going to train/fine-tune YOLO.

A pretrained model can be tested without our own training data.

But to make the model work reliably on **our particular manufactured part**, we'll eventually need images of our actual parts.

So:

### Phase 1

No custom dataset required yet.

Test public pretrained models.

### Phase 2

Collect our own images.

### Phase 3

Annotate the components.

### Phase 4

Fine-tune YOLO.

---

# 10. Dataset Plan

A reasonable starting target is approximately:

### 100–200 real images

of the actual part.

But **100–200 is not a strict requirement**.

Quality and diversity matter more than the raw number.

We want variations such as:

* Slight positional variation
* Different batches
* Different component appearances
* Small lighting variations
* Minor manufacturing variations
* Realistic production conditions

---

# 11. Do We Need Defective Images?

Not necessarily for the initial detector.

We can start with mostly **complete/good parts**.

For example:

```text
150 images

140 → Good parts
10  → Defective examples
```

Then, depending on the approach, we can generate additional missing-component examples.

For example:

```text
Good image
     ↓
Remove/mask component ROI
     ↓
Synthetic missing component
     ↓
Training image
```

This can help generate examples of:

* Missing nut
* Missing screw
* Missing pin
* Missing spring
* Missing washer

However, for **actual damage**, real defective examples are preferable.

---

# 12. Training Dataset Annotation

For YOLO object detection, we'd annotate the components in the images.

For example:

```text
Image
┌──────────────────────────┐
│                          │
│    [SCREW]      [NUT]    │
│                          │
│         [SPRING]         │
│                          │
│    [BOLT]       [NUT]    │
│                          │
└──────────────────────────┘
```

The annotations tell YOLO:

```text
This region = screw
This region = nut
This region = spring
This region = bolt
```

Then YOLO learns the visual characteristics of those components.

---

# 13. ROI-Based Detection

Because the part orientation is fixed, we don't necessarily need to run detection over the entire image at maximum scale.

We can define **Regions of Interest (ROIs)**.

For example:

```text
Full image
     ↓
Part alignment
     ↓
┌──────┐ ┌──────┐ ┌──────┐
│ J1   │ │ J2   │ │ J3   │
└──────┘ └──────┘ └──────┘
     ↓
Each region inspected separately
```

This is particularly useful because the screws and nuts in your image are **small compared with the complete part**.

Cropping them gives the AI much more visual information.

---

# 14. Handling Different Screws and Nuts

This is one of our biggest challenges.

Suppose the assembly contains:

```text
Screw A
Screw B
Screw C
Nut A
Nut B
Nut C
```

We shouldn't blindly assume:

> Every screw is interchangeable.

Instead, each inspection zone can have an expected component.

For example:

```text
Zone 1 → Expected Screw A
Zone 2 → Expected Screw B
Zone 3 → Expected Nut A
Zone 4 → Expected Nut C
```

Then the system can detect:

```text
Zone 1 → Screw A       ✅
Zone 2 → Screw C       ❌ WRONG COMPONENT
Zone 3 → Nothing       ❌ MISSING
Zone 4 → Nut C         ✅
```

---

# 15. Damage Detection

This is a separate but related problem.

For example:

```text
Normal screw
     ↓
    🔩
     ↓
PASS
```

versus:

```text
Bent screw
     ↓
    ╱🔩
     ↓
FAIL
```

A normal YOLO detector might still recognize the bent object as a "screw."

Therefore, we may eventually need a separate **defect/damage detection or anomaly-detection stage**.

Potential defect classes could include:

```text
Normal
Bent
Broken
Cracked
Deformed
Missing
Wrong component
```

For rare defects, **anomaly detection** may be worth investigating because we can train primarily using good parts.

---

# 16. Final Inspection Logic

The final software layer compares:

### Expected

```text
Zone 1 → Screw A
Zone 2 → Nut B
Zone 3 → Spring A
Zone 4 → Pin A
```

### Detected

```text
Zone 1 → Screw A
Zone 2 → Nothing
Zone 3 → Spring A
Zone 4 → Pin A
```

Then:

```text
Zone 1 → PASS
Zone 2 → FAIL
Zone 3 → PASS
Zone 4 → PASS
```

Final:

```text
╔══════════════════════════════╗
║       INSPECTION RESULT      ║
╠══════════════════════════════╣
║                              ║
║          ❌ REJECT            ║
║                              ║
║ Missing Component: Nut B     ║
║ Location: Zone 2             ║
║ Confidence: 98.4%            ║
║                              ║
╚══════════════════════════════╝
```

---

# 17. Accuracy Expectations

We shouldn't promise an accuracy number before testing the actual system.

However, because your setup has:

* Fixed orientation
* Controlled inspection zones
* Controlled camera
* Controlled lighting
* Limited component types
* Known expected locations

the problem is **much more constrained than general object detection**.

A reasonable development target could be:

| Stage                          |                      Target |
| ------------------------------ | --------------------------: |
| Initial pretrained model       |          Establish baseline |
| Fine-tuned component detection |                    ~95–99%+ |
| Missing-component inspection   |             ~98–99%+ target |
| Controlled industrial setup    | 99%+ potentially achievable |

These are **targets, not guaranteed results**.

For the final evaluation, we'll measure:

### Precision

How many detected defects were actually defects?

### Recall

How many actual defects did we find?

### False rejection rate

How many good parts did we incorrectly reject?

### Defect escape rate

How many defective parts incorrectly passed?

For manufacturing, **defect escape rate is particularly important**.

---

# 18. Camera Setup

The image you provided is useful for understanding the problem, but for the actual system we'd ideally use:

```text
              CAMERA
                 ↓
        ┌────────────────┐
        │                │
        │      PART      │
        │                │
        └────────────────┘
                 ↑
          controlled lighting
```

Preferably:

* Fixed camera
* Fixed distance
* Fixed angle
* Consistent background
* Diffused lighting
* High enough resolution for small screws/nuts

This will make the AI's job considerably easier.

---

# 19. Complete Development Procedure

This is the procedure I'd follow.

### **Step 1 — Define the components**

Identify every inspection-critical component.

```text
C01 → Screw
C02 → Nut
C03 → Spring
C04 → Pin
...
```

And assign each to an inspection location.

---

### **Step 2 — Define expected assembly**

Create a configuration such as:

```python
expected = {
    "J1": "screw_A",
    "J2": "nut_B",
    "J3": "spring_A",
    "J4": "pin_A"
}
```

---

### **Step 3 — Test existing models**

Find suitable pretrained industrial/fastener/spring YOLO models.

Run them against your actual images.

Determine:

* What they detect
* What they miss
* False detections
* Confidence
* Small-component performance

---

### **Step 4 — Establish an OpenCV pipeline**

Implement:

```text
Image
 ↓
Part detection
 ↓
Alignment
 ↓
Perspective correction
 ↓
ROI extraction
```

---

### **Step 5 — Evaluate pretrained YOLO**

Run YOLO on the ROIs.

Example:

```text
ROI 1 → Screw detected
ROI 2 → Nut detected
ROI 3 → Nothing
ROI 4 → Spring detected
```

---

### **Step 6 — Collect our own dataset**

If pretrained performance isn't sufficient:

**~100–200+ images** of actual parts as an initial dataset.

---

### **Step 7 — Annotate**

Annotate:

* Screws
* Nuts
* Springs
* Bolts
* Pins
* Washers
* Other required components

---

### **Step 8 — Fine-tune YOLO**

Use transfer learning from the pretrained industrial model rather than necessarily starting from zero.

---

### **Step 9 — Implement inspection logic**

Compare:

```text
EXPECTED
       VS
DETECTED
```

and determine:

```text
Present
Missing
Wrong
```

---

### **Step 10 — Add damage detection**

Once component presence is working, add:

```text
Normal
vs
Damaged
```

using supervised defect detection and/or anomaly detection.

---

### **Step 11 — Build the interface**

Show:

* Original image
* Detected components
* Bounding boxes
* Inspection zones
* Missing components
* Damaged components
* Confidence
* Final PASS/FAIL

---

### **Step 12 — Validate on unseen parts**

Keep a completely separate test set.

For example:

```text
200 images
│
├── 140 → Training
├── 30  → Validation
└── 30  → Final testing
```

The final test images should **not be used during training**.

Then calculate the actual performance.

---

# 20. Final Technology Stack

A practical stack would be:

```text
Python
  │
  ├── OpenCV
  │
  ├── Ultralytics YOLO
  │
  ├── PyTorch
  │
  ├── NumPy
  │
  └── Inspection / Rule Engine
```

Potentially later:

```text
FastAPI / Flask
      ↓
Inspection API

React / Web UI
      ↓
Inspection Dashboard
```

depending on how advanced you want the final application to be.

---

# 21. Final Project Concept

The complete idea can be summarized as:

> **Inspectra is an AI-powered automated visual inspection system for manufacturing assemblies. The system uses computer vision to align and analyze a fixed-orientation component, detects critical components such as screws, nuts, springs, bolts and pins using deep-learning-based object detection, and compares the detected components against the expected assembly configuration. It identifies missing, incorrectly placed or incorrect components and can be extended to detect damaged or deformed components. The system provides a component-level inspection result and an overall PASS/FAIL decision.**

### In short:

```text
                PART
                 ↓
              CAMERA
                 ↓
              OpenCV
       Alignment + ROIs
                 ↓
               YOLO
       Component Detection
                 ↓
       Expected vs Actual
                 ↓
       ┌─────────┴─────────┐
       ↓                   ↓
   Everything OK       Defect Found
       ↓                   ↓
    PASS ✅             FAIL ❌
                           ↓
                  Exact component
                    + location
                    + defect type
```

**Our immediate next step should be Step 1: create the complete list of components/features that must be checked on this particular part.** Once that list is established, we can determine exactly which existing YOLO models we should test and what data we actually need.
