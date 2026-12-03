"""
Append-only inspection history, stored as JSON Lines at data/history.jsonl.

Deliberately dependency-free and human-readable: a line per inspection, so
the file can be tailed, grepped, or loaded into pandas later without any
migration step. Writes are guarded by a lock because the HTTP server is
threaded.

Every record names its product. Records written before products existed have
no product_id — they still count in the all-products view, and never match a
product filter.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from config import settings

HISTORY_PATH: Path = settings.DATA_DIR / "history.jsonl"

_lock = threading.Lock()


def append(record: dict) -> None:
    """Append one inspection record. Creates data/ on first write."""
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, separators=(",", ":"))
    with _lock:
        with HISTORY_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def _matches(record: object, product_id: str | None) -> bool:
    return product_id is None or (isinstance(record, dict) and record.get("product_id") == product_id)


def recent(limit: int = 100, product_id: str | None = None) -> list[dict]:
    """Most recent records first, optionally for one product. Malformed lines are skipped, not fatal."""
    if not HISTORY_PATH.exists():
        return []
    with _lock:
        lines = HISTORY_PATH.read_text(encoding="utf-8").splitlines()

    records: list[dict] = []
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict) or not _matches(record, product_id):
            continue
        records.append(record)
        if len(records) >= limit:
            break
    return records


def summary(limit: int = 500, product_id: str | None = None) -> dict:
    """Aggregate counts over the most recent `limit` records, for the UI header."""
    records = recent(limit, product_id)
    total = len(records)
    passed = sum(1 for r in records if r.get("overall") == "PASS")

    # Which zones fail most often — drives the "top offenders" list.
    zone_failures: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    for record in records:
        # A zones record fails by zone ("J05"), a count record by the part it counts ("screw").
        rows = [(zone.get("zone_id", "?"), zone.get("status", "UNKNOWN")) for zone in record.get("zones") or []]
        rows += [(count.get("label", "?"), count.get("status", "UNKNOWN")) for count in record.get("counts") or []]
        for key, status in rows:
            status_counts[status] = status_counts.get(status, 0) + 1
            if status != "PASS":
                zone_failures[key] = zone_failures.get(key, 0) + 1

    return {
        "total": total,
        "passed": passed,
        "rejected": total - passed,
        "pass_rate": (passed / total) if total else None,
        "status_counts": status_counts,
        "zone_failures": dict(sorted(zone_failures.items(), key=lambda kv: -kv[1])),
    }


def clear(product_id: str | None = None) -> int:
    """Delete history records — every one, or only one product's. Returns how many were removed."""
    if not HISTORY_PATH.exists():
        return 0
    with _lock:
        lines = [line for line in HISTORY_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
        if product_id is None:
            HISTORY_PATH.unlink()
            return len(lines)

        keep: list[str] = []
        for line in lines:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                record = None
            if not _matches(record, product_id) or record is None:
                keep.append(line)
        removed = len(lines) - len(keep)
        temporary = HISTORY_PATH.with_name(HISTORY_PATH.name + ".tmp")
        temporary.write_text("".join(line + "\n" for line in keep), encoding="utf-8")
        temporary.replace(HISTORY_PATH)
        return removed
