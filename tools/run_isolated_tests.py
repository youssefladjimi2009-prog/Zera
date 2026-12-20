"""Run each test module in a fresh interpreter to isolate Qt object lifetimes."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    test_dir = repo / "tests"
    test_files = sorted(test_dir.glob("test_*.py"))
    if not test_files:
        print(f"No test modules found in {test_dir}", file=sys.stderr)
        return 2

    failures: list[tuple[Path, int]] = []
    for test_file in test_files:
        relative = test_file.relative_to(repo)
        print(f"\n=== {relative} ===", flush=True)
        result = subprocess.run(
            [sys.executable, "tools/run_one_test_module.py", str(relative)],
            cwd=repo,
            check=False,
        )
        if result.returncode:
            failures.append((relative, result.returncode))

    if failures:
        print("\nFailed test modules:")
        for test_file, status in failures:
            print(f"  {test_file}: exit status {status}")
        return 1

    print(f"\nAll {len(test_files)} test modules passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
