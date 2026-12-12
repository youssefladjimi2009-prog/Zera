"""Package the current PyInstaller build for macOS or Linux releases."""

from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"][
    "version"
]


def _run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def _architecture() -> str:
    machine = platform.machine().casefold()
    if machine in {"arm64", "aarch64"}:
        return "arm64"
    if machine in {"x86_64", "amd64"}:
        return "x86_64"
    raise SystemExit(f"Unsupported release architecture: {platform.machine()}")


def _require_executable(executable: Path) -> None:
    if not executable.is_file():
        raise SystemExit(f"PyInstaller output is missing: {executable}")


def _package_macos(output: Path, architecture: str) -> Path:
    bundle = ROOT / "dist" / "Zera.app"
    executable = bundle / "Contents" / "MacOS" / "JARVIS"
    _require_executable(executable)
    archive = output / f"Zera-macOS-{architecture}.zip"
    _run(
        [
            "ditto",
            "-c",
            "-k",
            "--sequesterRsrc",
            "--keepParent",
            str(bundle),
            str(archive),
        ]
    )
    return archive


def _package_linux(output: Path, architecture: str) -> Path:
    bundle = ROOT / "dist" / "JARVIS"
    executable = bundle / "JARVIS"
    _require_executable(executable)

    archive = output / f"Zera-Linux-{architecture}.tar.gz"
    readme = (
        "Zera for Linux\n"
        "===============\n\n"
        "Extract this archive, then run ./run-zera.sh from the extracted folder.\n"
        "This portable build targets Linux x86_64 and the X11/Xorg desktop session.\n"
        "Some features need system packages such as libportaudio2, pactl,\n"
        "brightnessctl, xdg-utils, systemd, or at. Wayland limits desktop input\n"
        "and cross-application screen capture.\n"
    )
    launcher = """#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE/Zera"
exec ./JARVIS "$@"
"""

    with tempfile.TemporaryDirectory(prefix="zera-linux-package-") as temporary:
        package_root = Path(temporary) / f"Zera-Linux-{architecture}"
        package_root.mkdir()
        shutil.copytree(bundle, package_root / "Zera", symlinks=True)
        (package_root / "README.txt").write_text(readme, encoding="utf-8")
        launcher_path = package_root / "run-zera.sh"
        launcher_path.write_text(launcher, encoding="utf-8", newline="\n")
        launcher_path.chmod(0o755)
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(package_root, arcname=package_root.name, recursive=True)
    return archive


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    args = parser.parse_args()

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    architecture = _architecture()

    if sys.platform == "darwin":
        archive = _package_macos(output, architecture)
    elif sys.platform.startswith("linux"):
        if architecture != "x86_64":
            raise SystemExit("The Linux release currently targets x86_64 only.")
        archive = _package_linux(output, architecture)
    else:
        raise SystemExit("Portable release packaging supports macOS and Linux only.")

    if not archive.is_file() or archive.stat().st_size == 0:
        raise SystemExit(f"The release archive was not created: {archive}")
    print(f"Created {archive.name} ({archive.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
