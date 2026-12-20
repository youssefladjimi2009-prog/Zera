"""Run one pytest module without cyclic-GC races in Qt/Shiboken teardown."""

from __future__ import annotations

import gc
import os
import sys


def main() -> int:
    gc.disable()

    import pytest

    status = int(pytest.main(["-x", "-q", *sys.argv[1:]]))
    sys.stdout.flush()
    sys.stderr.flush()
    return status


if __name__ == "__main__":
    os._exit(main())
