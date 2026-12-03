"""
Inspection engine — Steps 9 & 16 of the plan: "expected vs detected" logic.

This is deliberately independent of YOLO/OpenCV specifics — it just takes,
per zone, what was expected and what (if anything) was detected, and
produces a per-zone verdict plus an overall PASS/FAIL. Keeping this pure and
dependency-free makes it easy to unit test (see tests/test_inspection_engine.py).
"""

from dataclasses import dataclass
from enum import Enum

from config.components import MATCH_LEVELS, Component


class ZoneStatus(Enum):
    PASS = "PASS"
    MISSING = "MISSING"
    WRONG_COMPONENT = "WRONG_COMPONENT"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"


@dataclass(frozen=True)
class ZoneResult:
    zone_id: str
    expected_component_id: str
    detected_class: str | None      # None if nothing detected
    confidence: float | None
    status: ZoneStatus


@dataclass(frozen=True)
class InspectionResult:
    overall_pass: bool
    zone_results: list[ZoneResult]
    match_on: str                   # "variant" or "category" — how strictly zones were checked

    @property
    def failures(self) -> list[ZoneResult]:
        return [z for z in self.zone_results if z.status != ZoneStatus.PASS]


def evaluate_zone(
    zone_id: str,
    expected: Component,
    detected_class: str | None,
    confidence: float | None,
    min_accept_confidence: float,
    match_on: str = "variant",
) -> ZoneResult:
    """
    Decide a single zone's status.

    `match_on` sets how exact the detection must be (§14):

      "variant"   the detected class must be the expected part itself, e.g.
                  "spring_short". A different spring is WRONG_COMPONENT.
      "category"  any part of the right kind passes, e.g. any "spring". Only
                  for generic pretrained detectors that cannot tell variants
                  apart (Steps 3 and 5) — a wrong variant of the right kind
                  PASSES at this level.
    """
    if match_on not in MATCH_LEVELS:
        raise ValueError(f"match_on must be one of {MATCH_LEVELS}, got {match_on!r}")

    if detected_class is None:
        return ZoneResult(zone_id, expected.id, None, None, ZoneStatus.MISSING)

    if confidence is not None and confidence < min_accept_confidence:
        return ZoneResult(zone_id, expected.id, detected_class, confidence, ZoneStatus.LOW_CONFIDENCE)

    wanted = expected.variant if match_on == "variant" else expected.category
    if detected_class.strip().lower() != wanted.lower():
        return ZoneResult(zone_id, expected.id, detected_class, confidence, ZoneStatus.WRONG_COMPONENT)

    return ZoneResult(zone_id, expected.id, detected_class, confidence, ZoneStatus.PASS)


def run_inspection(
    zone_detections: dict[str, tuple[str | None, float | None]],
    expected_assembly: dict[str, str],
    components: dict[str, Component],
    min_accept_confidence: float,
    match_on: str = "variant",
) -> InspectionResult:
    """
    zone_detections: zone_id -> (detected_class_or_None, confidence_or_None)
    expected_assembly: zone_id -> expected component_id
    components: component_id -> Component, the product's catalogue
    """
    zone_results = []
    for zone_id, expected_component_id in expected_assembly.items():
        detected_class, confidence = zone_detections.get(zone_id, (None, None))
        zone_results.append(
            evaluate_zone(
                zone_id,
                components[expected_component_id],
                detected_class,
                confidence,
                min_accept_confidence,
                match_on,
            )
        )

    overall_pass = all(z.status == ZoneStatus.PASS for z in zone_results)
    return InspectionResult(overall_pass=overall_pass, zone_results=zone_results, match_on=match_on)


# --- count mode -----------------------------------------------------------
#
# A count product (config/catalog.py, "mode": "count") has no fixed zones: the part is
# photographed in any pose and the detector looks at the whole frame. What is checked is
# how many of each part it found, e.g. "3 of 4 screws".


class CountStatus(Enum):
    PASS = "PASS"                      # exactly as many as expected
    MISSING = "MISSING"                # fewer, even counting the doubtful detections
    LOW_CONFIDENCE = "LOW_CONFIDENCE"  # fewer, but doubtful detections could make up the gap
    EXTRA = "EXTRA"                    # more than expected: a double detection or a stray part


@dataclass(frozen=True)
class CountResult:
    label: str                  # the detector class counted, e.g. "screw"
    component_ids: list[str]    # the components that share that class
    expected: int
    found: int                  # detections at or above the accept threshold
    doubtful: int               # detections below it, not counted
    status: CountStatus


@dataclass(frozen=True)
class CountInspectionResult:
    overall_pass: bool
    count_results: list[CountResult]
    match_on: str
    unexpected: dict[str, int]  # confident detections of classes this product doesn't count

    @property
    def failures(self) -> list[CountResult]:
        return [c for c in self.count_results if c.status != CountStatus.PASS]


def run_count_inspection(
    detections: list[tuple[str, float]],
    expected_counts: dict[str, int],
    components: dict[str, Component],
    min_accept_confidence: float,
    match_on: str = "variant",
) -> CountInspectionResult:
    """
    detections: every (class_name, confidence) the detector found in the frame
    expected_counts: component_id -> how many must be found
    components: component_id -> Component, the product's catalogue

    Components with the same detector class are counted together: two components that are
    both "bolt_A", with 3 and 2 expected, need 5 "bolt_A" detections.
    """
    if match_on not in MATCH_LEVELS:
        raise ValueError(f"match_on must be one of {MATCH_LEVELS}, got {match_on!r}")

    def label_of(component: Component) -> str:
        return (component.variant if match_on == "variant" else component.category).lower()

    wanted: dict[str, tuple[int, list[str]]] = {}
    for component_id, expected in expected_counts.items():
        label = label_of(components[component_id])
        total, ids = wanted.get(label, (0, []))
        wanted[label] = (total + expected, ids + [component_id])

    found: dict[str, int] = {}
    doubtful: dict[str, int] = {}
    for class_name, confidence in detections:
        label = class_name.strip().lower()
        bucket = found if confidence >= min_accept_confidence else doubtful
        bucket[label] = bucket.get(label, 0) + 1

    results = []
    for label, (expected, component_ids) in wanted.items():
        sure, unsure = found.get(label, 0), doubtful.get(label, 0)
        if sure == expected:
            status = CountStatus.PASS
        elif sure > expected:
            status = CountStatus.EXTRA
        elif sure + unsure >= expected:
            status = CountStatus.LOW_CONFIDENCE
        else:
            status = CountStatus.MISSING
        results.append(CountResult(label, component_ids, expected, sure, unsure, status))

    unexpected = {label: n for label, n in found.items() if label not in wanted}
    overall_pass = all(r.status == CountStatus.PASS for r in results)
    return CountInspectionResult(overall_pass, results, match_on, unexpected)
