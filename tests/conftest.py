"""Initialize the selected Qt binding before legacy PyQt6 test imports."""

# The application aliases PyQt6 imports to PySide6 when PySide6 is selected.
# HTTPX imports httpcore lazily, so prime it before PySide installs Shiboken's
# import hook. Local-provider tests exercise the first transport after Qt setup.
import httpcore as _httpcore  # noqa: F401

# Pytest imports test modules before application modules, so establish the
# alias here before collection reaches tests that still use the PyQt6 names.
from core import qt as _qt_binding  # noqa: F401
