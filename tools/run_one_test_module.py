"""Run one pytest module without cyclic-GC races in Qt/Shiboken teardown."""

from __future__ import annotations

import gc
import os
import sys


def main() -> int:
    gc.disable()

    import pytest

    class _ExitAfterSessionFinish:
        """Skip interpreter-level Qt teardown after pytest reports results."""

        @pytest.hookimpl(trylast=True)
        def pytest_sessionfinish(self, session, exitstatus):
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(int(exitstatus))

    return int(
        pytest.main(
            ["-x", "-q", *sys.argv[1:]], plugins=[_ExitAfterSessionFinish()]
        )
    )


if __name__ == "__main__":
    os._exit(main())
