"""Run one pytest module without cyclic-GC races in Qt/Shiboken teardown."""

from __future__ import annotations

import gc
import sys


def main() -> int:
    gc.disable()

    import pytest

    return int(pytest.main(["-x", "-q", *sys.argv[1:]]))


if __name__ == "__main__":
    raise SystemExit(main())
