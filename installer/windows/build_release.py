"""Clean release packaging orchestrator for CobaltKey.

Builds standalone binaries in an isolated temporary directory so `build/` and `dist/`
never clutter the project root, verifies only runtime files are included, places final
installers in `releases/<platform>/`, and cleans up all temporary build artifacts.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.0.0"

INNO_CANDIDATES = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 7" / "ISCC.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
)


def _find_iscc() -> Path | None:
    which = shutil.which("iscc")
    if which:
        return Path(which)
    for candidate in INNO_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def _run(cmd: list[str], env: dict[str, str] | None = None) -> None:
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=str(ROOT), env=env, check=True)


def _verify_no_dev_artifacts(staged_dir: Path) -> None:
    """Ensure source trees, tests, and dev caches are not exposed inside staged output."""
    forbidden_names = {"tests", "docs", ".git", ".venv", "__pycache__", "pytest", "PyInstaller"}
    for path in staged_dir.rglob("*"):
        if path.name in forbidden_names:
            raise RuntimeError(f"Unexpected dev artifact found in staged bundle: {path}")


def build_windows(*, portable_zip: bool = True, installer: bool = True) -> list[Path]:
    release_dir = ROOT / "releases" / "windows"
    release_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []

    spec_path = ROOT / "installer" / "windows" / "CobaltKey.spec"
    iss_path = ROOT / "installer" / "windows" / "setup.iss"

    with tempfile.TemporaryDirectory(prefix="cobaltkey_win_build_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        work_dir = tmp_root / "work"
        dist_dir = tmp_root / "dist"

        env = os.environ.copy()
        env["COBALTKEY_BUILD_MODE"] = "onedir"
        _run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--clean",
                "--workpath",
                str(work_dir),
                "--distpath",
                str(dist_dir),
                str(spec_path),
            ],
            env=env,
        )

        staged_app_dir = dist_dir / "CobaltKey"
        if not (staged_app_dir / "CobaltKey.exe").exists():
            raise RuntimeError("PyInstaller did not produce CobaltKey.exe in staged directory.")
        _verify_no_dev_artifacts(staged_app_dir)

        if portable_zip:
            zip_path = release_dir / f"CobaltKey-{VERSION}-win64-portable.zip"
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for item in staged_app_dir.rglob("*"):
                    if item.is_file():
                        zf.write(item, arcname=str(Path("CobaltKey") / item.relative_to(staged_app_dir)))
            outputs.append(zip_path)

        if installer:
            iscc = _find_iscc()
            if iscc is None:
                raise RuntimeError(
                    "Inno Setup compiler (ISCC.exe) was not found. Install Inno Setup 6 or 7 to build the Windows installer."
                )
            inno_out = tmp_root / "inno_out"
            inno_out.mkdir(parents=True, exist_ok=True)
            last_exc: Exception | None = None
            for attempt in range(1, 4):
                try:
                    _run(
                        [
                            str(iscc),
                            f"/DSTAGING_DIR={staged_app_dir}",
                            f"/DOUTPUT_DIR={inno_out}",
                            str(iss_path),
                        ]
                    )
                    last_exc = None
                    break
                except subprocess.CalledProcessError as exc:
                    last_exc = exc
                    print(f"ISCC attempt {attempt} failed, retrying after brief wait...")
                    time.sleep(2)
            if last_exc is not None:
                raise last_exc

            built_setup = inno_out / f"CobaltKey-Setup-{VERSION}-win64.exe"
            if not built_setup.exists():
                raise RuntimeError("Inno Setup finished but expected installer executable was not found.")
            final_setup = release_dir / built_setup.name
            shutil.move(str(built_setup), str(final_setup))
            outputs.append(final_setup)

    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Build CobaltKey standalone installers.")
    parser.add_argument("--no-zip", action="store_true", help="Skip portable zip generation")
    parser.add_argument("--no-installer", action="store_true", help="Skip Inno Setup installer")
    args = parser.parse_args()

    system = platform.system()
    if system == "Windows":
        built = build_windows(portable_zip=not args.no_zip, installer=not args.no_installer)
        for path in built:
            print(f"Built artifact: {path}")
        return 0

    print(
        f"Use installer/macos/build_dmg.sh on macOS or installer/linux/build_linux.sh on Linux (current OS: {system})."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
