"""Initialize the selected Qt binding before legacy PyQt6 test imports."""

import gc

# The application aliases PyQt6 imports to PySide6 when PySide6 is selected.
# HTTPX imports httpcore lazily, so prime it before PySide installs Shiboken's
# import hook. Local-provider tests exercise the first transport after Qt setup.
import httpcore as _httpcore  # noqa: F401
import pytest

# Pytest imports test modules before application modules, so establish the
# alias here before collection reaches tests that still use the PyQt6 names.
from core import qt as _qt_binding  # noqa: F401


@pytest.fixture(autouse=True)
def _delete_qt_widgets_after_test():
    """Flush deferred QWidget deletion before the shared QApplication is reused."""
    yield

    from PyQt6.QtCore import QEvent
    from PyQt6.QtWidgets import QApplication
    from core.qt import isdeleted

    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        try:
            if not isdeleted(widget):
                widget.hide()
                widget.deleteLater()
        except RuntimeError:
            continue
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
