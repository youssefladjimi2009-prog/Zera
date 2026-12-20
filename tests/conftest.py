"""Initialize the selected Qt binding before legacy PyQt6 test imports."""

# The application aliases PyQt6 imports to PySide6 when PySide6 is selected.
# httpcore loads h11 lazily, so prime it before PySide installs Shiboken's
# import hook. Local-provider tests exercise that first request after Qt setup.
import h11 as _h11  # noqa: F401

# Pytest imports test modules before application modules, so establish the
# alias here before collection reaches tests that still use the PyQt6 names.
from core import qt as _qt_binding  # noqa: F401
