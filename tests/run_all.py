"""
Run every test in tests/ without pytest, which isn't installed at Tier 0.

    python tests/run_all.py
"""

import importlib.util
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))


def main() -> int:
    passed = failed = 0
    for path in sorted(HERE.glob("test_*.py")):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for name, test in vars(module).items():
            if not name.startswith("test_") or not callable(test):
                continue
            try:
                test()
            except Exception:  # noqa: BLE001 - report every failure, keep going
                failed += 1
                print(f"FAIL  {path.name}::{name}")
                traceback.print_exc()
            else:
                passed += 1
    print(f"{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
