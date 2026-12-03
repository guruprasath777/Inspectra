"""
The Identify audit log: what was found, when, by which model, from which picture.

Stored as JSON Lines at data/identify_log.jsonl, one line per result, kept apart from the
inspection history (data/history.jsonl): Identify gives no verdict and has no product. Each line
holds the plain-language summary ("1 nut and 2 bolts found") as well as the counts, so the file
reads on its own.

Auto mode identifies the camera about once a second. An auto result is only logged when it
differs from the last line for the same source and model, so a part left in view is one line,
not thousands. A press of Identify is always logged. There is deliberately no way to clear the
log from the app: it is an audit trail.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path

from config import settings

LOG_PATH: Path = settings.DATA_DIR / "identify_log.jsonl"

_lock = threading.Lock()
_last: dict | None = None  # the newest line, so auto mode doesn't re-read the file every second


def part_name(class_name: str, count: int) -> str:
    """"hex_nut" -> "hex nut", and "hex nuts" when there is more than one."""
    name = class_name.replace("_", " ").strip()
    return name if count == 1 else f"{name}s"


def sentence(counts: dict[str, int]) -> str:
    """{"nut": 1, "bolt": 2} -> "1 nut and 2 bolts found"; nothing -> "No parts found"."""
    parts = [f"{n} {part_name(name, n)}" for name, n in counts.items() if n > 0]
    if not parts:
        return "No parts found"
    listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    return f"{listed} found"


def _source_key(source: dict) -> str:
    return f"{source.get('kind')}:{source.get('name', source.get('index'))}"


def record(result: dict, source: dict, auto: bool = False) -> dict | None:
    """
    Log one Identify result. `source` says where the picture came from: {"kind": "camera",
    "index": 0}, {"kind": "stored", "name": "f01_0001.jpg"} or {"kind": "upload", "name": ...}.
    Returns the logged entry, or None when an auto result repeats the last line.
    """
    global _last
    counts = dict(result.get("counts") or {})
    entry = {
        "id": uuid.uuid4().hex[:12],
        "time": datetime.now().isoformat(timespec="seconds"),
        "model": result.get("model"),
        "source": source,
        "auto": bool(auto),
        "summary": sentence(counts),
        "counts": counts,
        "total": sum(counts.values()),
        "confidence_threshold": result.get("confidence_threshold"),
    }
    with _lock:
        last = _last if _last is not None else (_read_tail(1) or [None])[0]
        if (
            auto
            and last is not None
            and last.get("model") == entry["model"]
            and _source_key(last.get("source") or {}) == _source_key(source)
            and last.get("counts") == counts
        ):
            return None
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
        _last = entry
    return entry


def _read_tail(limit: int) -> list[dict]:
    """Newest entries first. Malformed lines are skipped. Call with _lock held."""
    if not LOG_PATH.exists():
        return []
    entries: list[dict] = []
    for line in reversed(LOG_PATH.read_text(encoding="utf-8").splitlines()):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
            if len(entries) >= limit:
                break
    return entries


def recent(limit: int = 100) -> list[dict]:
    """The newest `limit` entries, newest first."""
    with _lock:
        return _read_tail(max(1, min(limit, 1000)))


def total() -> int:
    """How many entries the log holds."""
    with _lock:
        if not LOG_PATH.exists():
            return 0
        return sum(1 for line in LOG_PATH.read_text(encoding="utf-8").splitlines() if line.strip())
