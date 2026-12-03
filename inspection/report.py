"""
Formats an InspectionResult into a human-readable report — the text form of
the plan's §16 result box. The CLI prints it and every console record stores it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from inspection.engine import CountInspectionResult, CountStatus, InspectionResult, ZoneStatus

if TYPE_CHECKING:
    from config.catalog import Product

RULE_WIDTH = 48


def _where(product: Product, zone_id: str) -> str:
    location = product.zones[zone_id].location
    return f"{zone_id} ({location})" if location else zone_id


def format_report(result: InspectionResult, product: Product) -> str:
    lines = []
    header = "PASS" if result.overall_pass else "REJECT"
    lines.append("=" * RULE_WIDTH)
    lines.append(f"{product.name} ({product.id}) — INSPECTION RESULT: {header}")
    lines.append("=" * RULE_WIDTH)

    for zone in result.zone_results:
        expected = product.components[zone.expected_component_id]
        conf_str = f"{zone.confidence:.1%}" if zone.confidence is not None else "n/a"
        detected_str = zone.detected_class if zone.detected_class else "nothing"
        lines.append(
            f"[{_where(product, zone.zone_id)}] expected={expected.name} ({expected.variant})  "
            f"detected={detected_str} (conf={conf_str})  -> {zone.status.value}"
        )

    if result.failures:
        lines.append("-" * RULE_WIDTH)
        lines.append("Failure reasons:")
        for zone in result.failures:
            expected = product.components[zone.expected_component_id]
            where = _where(product, zone.zone_id)
            if zone.status == ZoneStatus.MISSING:
                lines.append(f"  - Missing {expected.name} at {where}")
            elif zone.status == ZoneStatus.WRONG_COMPONENT:
                wanted = expected.variant if result.match_on == "variant" else expected.category
                lines.append(f"  - Wrong component at {where}: expected {wanted}, found {zone.detected_class}")
            elif zone.status == ZoneStatus.LOW_CONFIDENCE:
                lines.append(
                    f"  - Low-confidence detection at {where}: {expected.name} seen at {zone.confidence:.1%}"
                )

    if result.match_on == "category":
        lines.append("-" * RULE_WIDTH)
        lines.append("Checked by type only: a wrong variant of the right type would pass.")

    return "\n".join(lines)


def _count_name(product: Product, component_ids: list[str], label: str) -> str:
    if len(component_ids) == 1:
        return product.components[component_ids[0]].name
    return label


def format_count_report(result: CountInspectionResult, product: Product) -> str:
    """The count-mode result box: how many of each part were found, and why it failed."""
    lines = []
    header = "PASS" if result.overall_pass else "REJECT"
    lines.append("=" * RULE_WIDTH)
    lines.append(f"{product.name} ({product.id}) — INSPECTION RESULT: {header}")
    lines.append("=" * RULE_WIDTH)

    for row in result.count_results:
        name = _count_name(product, row.component_ids, row.label)
        doubt = f", {row.doubtful} doubtful" if row.doubtful else ""
        lines.append(f"[{row.label}] {name}: found {row.found} of {row.expected}{doubt}  -> {row.status.value}")

    if result.failures:
        lines.append("-" * RULE_WIDTH)
        lines.append("Failure reasons:")
        for row in result.failures:
            name = _count_name(product, row.component_ids, row.label)
            if row.status == CountStatus.MISSING:
                lines.append(f"  - Missing {row.expected - row.found} × {name}: found {row.found} of {row.expected}")
            elif row.status == CountStatus.LOW_CONFIDENCE:
                lines.append(
                    f"  - {name}: only {row.found} of {row.expected} found with confidence; "
                    f"{row.doubtful} more seen too faintly to count"
                )
            elif row.status == CountStatus.EXTRA:
                lines.append(f"  - {name}: found {row.found}, expected {row.expected} — a double detection or a stray part")

    if result.unexpected:
        lines.append("-" * RULE_WIDTH)
        seen = ", ".join(f"{n} × {label}" for label, n in result.unexpected.items())
        lines.append(f"Also seen, not counted: {seen}")

    if result.match_on == "category":
        lines.append("-" * RULE_WIDTH)
        lines.append("Checked by type only: a wrong variant of the right type would be counted.")

    return "\n".join(lines)
