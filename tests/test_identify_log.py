"""
Tests for api/identify_log.py — every Identify result is written to the audit log in plain words,
and auto mode doesn't repeat a result that hasn't changed.

Run with:
    python tests/test_identify_log.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import identify_log  # noqa: E402

CAMERA = {"kind": "camera", "index": 0}


def _result(counts, model="fasteners_merged.pt"):
    return {"model": model, "counts": counts, "confidence_threshold": 0.35}


def _with_log(test):
    def run():
        original = identify_log.LOG_PATH
        with tempfile.TemporaryDirectory() as directory:
            identify_log.LOG_PATH = Path(directory, "identify_log.jsonl")
            identify_log._last = None
            try:
                test()
            finally:
                identify_log.LOG_PATH = original
                identify_log._last = None

    run.__name__ = test.__name__
    return run


def test_sentence_reads_naturally():
    assert identify_log.sentence({"nut": 1}) == "1 nut found"
    assert identify_log.sentence({"nut": 1, "bolt": 2}) == "1 nut and 2 bolts found"
    assert identify_log.sentence({"hex_nut": 2, "bolt": 1, "washer": 3}) == "2 hex nuts, 1 bolt and 3 washers found"
    assert identify_log.sentence({}) == "No parts found"


@_with_log
def _every_press_is_logged_newest_first():
    first = identify_log.record(_result({"nut": 1}), {"kind": "stored", "name": "a.jpg"})
    second = identify_log.record(_result({"nut": 1}), {"kind": "stored", "name": "a.jpg"})
    assert first and second, "a press of Identify is always logged, even when nothing changed"
    entries = identify_log.recent()
    assert [e["id"] for e in entries] == [second["id"], first["id"]]
    assert entries[0]["summary"] == "1 nut found" and entries[0]["total"] == 1
    assert identify_log.total() == 2


def test_every_press_is_logged_newest_first():
    _every_press_is_logged_newest_first()


@_with_log
def _auto_logs_only_changes():
    assert identify_log.record(_result({"nut": 1}), CAMERA, auto=True)
    assert identify_log.record(_result({"nut": 1}), CAMERA, auto=True) is None
    assert identify_log.record(_result({"nut": 1, "bolt": 1}), CAMERA, auto=True)
    # Another camera, or another model, is a change too.
    assert identify_log.record(_result({"nut": 1, "bolt": 1}), {"kind": "camera", "index": 2}, auto=True)
    assert identify_log.record(_result({"nut": 1, "bolt": 1}, "f01.pt"), {"kind": "camera", "index": 2}, auto=True)
    assert identify_log.total() == 4


def test_auto_logs_only_changes():
    _auto_logs_only_changes()


@_with_log
def _a_bad_line_does_not_break_the_log():
    identify_log.record(_result({"washer": 2}), CAMERA)
    with identify_log.LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write("not json\n")
    identify_log._last = None
    assert [e["summary"] for e in identify_log.recent()] == ["2 washers found"]


def test_a_bad_line_does_not_break_the_log():
    _a_bad_line_does_not_break_the_log()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print(f"ok  {name}")
