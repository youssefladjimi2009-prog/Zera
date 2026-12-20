"""Initialize the selected Qt binding before legacy PyQt6 test imports."""

# Pytest imports test modules before application modules, so establish the
# selected Qt binding before collection reaches legacy PyQt6 imports.
from core import qt as _qt_binding  # noqa: F401
