"""Run one pytest module without cyclic-GC races in Qt/Shiboken teardown."""

from __future__ import annotations

import gc
import sys


def main() -> int:
    gc.disable()

    import pytest

    exit_code = int(pytest.main(["-x", "-q", *sys.argv[1:]]))
    _dispose_qt_widgets()
    gc.collect()
    return exit_code


def _dispose_qt_widgets() -> None:
    """Destroy top-level Qt windows while QApplication is still alive."""
    try:
        from PyQt6.QtCore import QEvent
        from PyQt6.QtWidgets import QApplication
    except ImportError:
        return

    app = QApplication.instance()
    if app is None:
        return

    for widget in tuple(app.topLevelWidgets()):
        widget.close()
        widget.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


if __name__ == "__main__":
    raise SystemExit(main())
