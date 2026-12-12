"""Build and package the single Windows JARVIS application."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], *, cwd: Path = ROOT) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    parser.add_argument(
        "--repo-url", default="https://github.com/youssefladjimi2009-prog/Zera"
    )
    parser.add_argument("--channel", default="stable")
    args = parser.parse_args()

    if sys.platform != "win32":
        raise SystemExit("The production Windows installer must be built on Windows.")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"][
        "version"
    ]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"Release version must be MAJOR.MINOR.PATCH, got {version!r}")
    if not shutil.which("vpk"):
        raise SystemExit("Install Velopack CLI first: dotnet tool install -g vpk")

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    # Keep release builds separate from a developer's existing dist/ output.
    with tempfile.TemporaryDirectory(prefix="zera-windows-build-") as temporary:
        build_root = Path(temporary)
        dist = build_root / "dist"
        app_dist = dist / "JARVIS"
        run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--distpath",
                str(dist),
                "--workpath",
                str(build_root / "work"),
                "JARVIS.spec",
            ]
        )
        app_exe = app_dist / "JARVIS.exe"
        if not app_exe.is_file():
            raise SystemExit(f"Main application build did not produce {app_exe}")
        run([str(app_exe), "--smoke-test"])

        run(
            [
                "vpk",
                "pack",
                "--packId",
                "JARVIS",
                "--packVersion",
                version,
                "--packDir",
                str(app_dist),
                "--mainExe",
                "JARVIS.exe",
                "--packTitle",
                "JARVIS",
                "--channel",
                args.channel,
                "--runtime",
                "win-x64",
                "--icon",
                str(ROOT / "config" / "jarvis.ico"),
                "--outputDir",
                str(output),
                "--packAuthors",
                "JARVIS",
            ]
        )
    # Keep the existing JARVIS-named installer for update-channel
    # compatibility, and attach a Zera-branded copy for new website downloads.
    installer = output / "JARVIS-stable-Setup.exe"
    if not installer.is_file():
        raise SystemExit(f"Velopack did not produce the expected installer: {installer}")
    shutil.copy2(installer, output / "Zera-Windows-Setup.exe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
