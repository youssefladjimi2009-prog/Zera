# PyInstaller onedir build consumed by Velopack. User config and data are
# intentionally excluded: all mutable state lives in LocalAppData/JARVIS.
import os
import sys
import tomllib
import importlib.util
from PyInstaller.utils.hooks import collect_all, collect_submodules
from pathlib import Path

root = Path(SPECPATH)

if sys.platform == "win32":
    build_icon = root / "config" / "jarvis.ico"
elif sys.platform == "darwin":
    configured_icon = os.environ.get("JARVIS_BUILD_ICON", "").strip()
    build_icon = Path(configured_icon) if configured_icon else None
else:
    build_icon = None

if build_icon is not None and not build_icon.is_file():
    build_icon = None
datas = []
# Ship only runtime assets. Fonts are not registered or used by the UI; the
# app icon is already embedded as config/jarvis.ico.
for folder in (
    "assets/icons",
    "assets/vendor",
    "dashboard",
    "actions",
    "locales",
):
    candidate = root / folder
    if candidate.exists():
        datas.append((str(candidate), folder))

brand_logo = root / "assets" / "desktop" / "interfays_icon.png"
if brand_logo.exists():
    datas.append((str(brand_logo), "assets/desktop"))

agent_logo = root / "assets" / "desktop" / "agent_logo.png"
if agent_logo.exists():
    datas.append((str(agent_logo), "assets/desktop"))

robot_portrait = root / "assets" / "desktop" / "jarvis_robot.jpg"
if robot_portrait.exists():
    datas.append((str(robot_portrait), "assets/desktop"))

for model_path in (
    "models/face/face_landmarker.task",
    "models/hands/palm_detection_mediapipe_2023feb.onnx",
    "models/hands/handpose_estimation_mediapipe_2023feb.onnx",
):
    model_file = root / model_path
    if model_file.exists():
        datas.append((str(model_file), str(model_file.relative_to(root).parent)))

# These packages are discovered from source at runtime. Stage their files one
# by one so development-only modules are not shipped with the desktop app.
for folder in ("providers", "plugins"):
    candidate = root / folder
    if not candidate.exists():
        continue
    for path in candidate.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if (folder, path.name) in {
            ("providers", "_tests.py"),
            ("plugins", "_template.py"),
        }:
            continue
        datas.append((str(path), str(path.relative_to(root).parent)))
datas.extend([
    (str(root / "core" / "promt.txt"), "core"),
    (str(root / "config.yaml"), "."),
    (str(root / "pyproject.toml"), "."),
    (str(root / "config" / "jarvis.ico"), "config"),
])

def runtime_submodules(package):
    """Collect runtime modules while filtering tests before hidden-import analysis."""
    excluded_parts = {"tests", "testing"}

    def include(name):
        return not any(
            part in excluded_parts or part.startswith(("test_", "_test"))
            for part in name.split(".")
        )

    # Filtering at collection time prevents test-only modules (notably the
    # large google.genai.tests tree) from entering PyInstaller's analysis.
    return collect_submodules(package, filter=include)


# Playwright is imported dynamically by browser actions. Collect its Python
# modules and the bundled Node driver assets explicitly; collecting only
# submodules leaves frozen builds without the "playwright" package at runtime.
playwright_datas, playwright_binaries, playwright_hiddenimports = collect_all(
    "playwright",
    include_py_files=False,
)
datas.extend(playwright_datas)
binaries = list(playwright_binaries)

# The central HUD uses the MediaPipe Tasks API for local facial landmarks.
# Collect its native/runtime modules only when installed in this build env.
qt_binding = "PySide6" if importlib.util.find_spec("PySide6") else "PyQt6"
qt_hiddenimports = [
    f"{qt_binding}.QtCore",
    f"{qt_binding}.QtGui",
    f"{qt_binding}.QtWidgets",
    f"{qt_binding}.QtNetwork",
    f"{qt_binding}.QtMultimedia",
    f"{qt_binding}.QtMultimediaWidgets",
    f"{qt_binding}.QtOpenGL",
    f"{qt_binding}.QtWebChannel",
    f"{qt_binding}.QtWebEngineWidgets",
    "shiboken6" if qt_binding == "PySide6" else "PyQt6.sip",
]

mediapipe_hiddenimports = []
try:
    mediapipe_datas, mediapipe_binaries, mediapipe_hiddenimports = collect_all(
        "mediapipe"
    )
    datas.extend(mediapipe_datas)
    binaries.extend(mediapipe_binaries)
except (ImportError, ModuleNotFoundError):
    pass

# Both local speech engines are first-party settings choices and are declared
# as project dependencies. Their imports are dynamic, so collect package
# modules and native runtime libraries explicitly for the frozen release.
speech_hiddenimports = []
for package in ("faster_whisper", "ctranslate2", "piper"):
    package_datas, package_binaries, package_hiddenimports = collect_all(package)
    datas.extend(package_datas)
    binaries.extend(package_binaries)
    speech_hiddenimports.extend(package_hiddenimports)

hiddenimports = [
    *qt_hiddenimports,
    *playwright_hiddenimports,
    *speech_hiddenimports,
    *mediapipe_hiddenimports,
]
for package in (
    "actions",
    "plugins",
    "providers",
    "google.genai",
    "sounddevice",
    "pynput",
):
    try:
        hiddenimports += runtime_submodules(package)
    except (ImportError, ModuleNotFoundError):
        # Optional integrations are guarded at runtime; a missing optional
        # package must not prevent a build for the current target platform.
        pass

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tests", "tkinter", "google.genai.tests"],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JARVIS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    icon=str(build_icon) if build_icon is not None else None,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="JARVIS",
)

if sys.platform == "darwin":
    app_version = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))[
        "project"
    ]["version"]
    app = BUNDLE(
        coll,
        name="Zera.app",
        icon=str(build_icon) if build_icon is not None else None,
        bundle_identifier="com.youssefladjimi.zera",
        version=app_version,
        info_plist={
            "CFBundleDisplayName": "Zera",
            "CFBundleName": "Zera",
            "NSPrincipalClass": "NSApplication",
            "NSCameraUsageDescription": (
                "Zera uses the camera only after you start its local HUD preview."
            ),
            "NSMicrophoneUsageDescription": (
                "Zera uses the microphone when you start a voice session."
            ),
            "LSMinimumSystemVersion": "12.0",
        },
    )
