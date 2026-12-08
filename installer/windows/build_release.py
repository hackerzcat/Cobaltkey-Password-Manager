"""Clean release packaging orchestrator for CobaltKey.

Builds standalone Windows binaries in an isolated temporary directory so `build/` and
`dist/` never clutter the project root, moves the verified installer executable directly
into the parent `installer/` directory, and deletes the `windows/` build folder upon
successful completion.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

WINDOWS_DIR = Path(__file__).resolve().parent
INSTALLER_DIR = WINDOWS_DIR.parent
ROOT = INSTALLER_DIR.parent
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


def _clear_readonly_and_retry(func, path: str) -> None:
    """Clear read-only attributes on Windows before retrying removal."""
    os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    func(path)


def _rmtree_force(path: Path) -> None:
    """Recursively remove a directory tree across Python 3.10+ versions."""
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=lambda func, p, _exc: _clear_readonly_and_retry(func, p))
    else:
        shutil.rmtree(path, onerror=lambda func, p, _exc: _clear_readonly_and_retry(func, p))


def _cleanup_windows_dir(verified_exe: Path) -> None:
    """Delete installer/windows/ only after verifying the moved .exe installer."""
    exe_resolved = verified_exe.resolve()
    installer_resolved = INSTALLER_DIR.resolve()
    win_resolved = WINDOWS_DIR.resolve()
    root_resolved = ROOT.resolve()

    if not exe_resolved.is_file() or exe_resolved.stat().st_size <= 0:
        raise RuntimeError(f"Refusing cleanup: verified installer missing or empty: {verified_exe}")
    if exe_resolved.parent != installer_resolved:
        raise RuntimeError(f"Refusing cleanup: installer is not in {INSTALLER_DIR}: {verified_exe}")
    if win_resolved in exe_resolved.parents:
        raise RuntimeError(f"Refusing cleanup: installer is still inside {WINDOWS_DIR}: {verified_exe}")
    if win_resolved.name != "windows" or win_resolved.parent != installer_resolved or win_resolved == root_resolved:
        raise RuntimeError(f"Refusing cleanup: unexpected windows directory path: {WINDOWS_DIR}")

    cwd = Path.cwd().resolve()
    if cwd == win_resolved or win_resolved in cwd.parents:
        os.chdir(str(installer_resolved))

    for child in list(win_resolved.iterdir()):
        if child.is_dir() and not child.is_symlink():
            _rmtree_force(child)
        else:
            try:
                child.unlink()
            except PermissionError:
                os.chmod(child, stat.S_IWRITE | stat.S_IREAD)
                child.unlink()

    for _ in range(3):
        try:
            win_resolved.rmdir()
            return
        except PermissionError:
            time.sleep(0.2)

    print(
        f"Note: Removed all build files inside {win_resolved}, but the empty folder is "
        "currently locked by your active shell/window. Change directory out of it (cd ..) to remove it."
    )


def build_windows(*, portable_zip: bool = False, installer: bool = True) -> list[Path]:
    outputs: list[Path] = []
    final_setup: Path | None = None

    spec_path = WINDOWS_DIR / "CobaltKey.spec"
    iss_path = WINDOWS_DIR / "setup.iss"
    main_py = ROOT / "src" / "main.py"

    if not spec_path.is_file() or not iss_path.is_file():
        raise RuntimeError(f"Required Windows build files were not found in {WINDOWS_DIR}.")
    if not main_py.is_file():
        raise RuntimeError(
            f"Application source entry point not found at {main_py}. "
            "Download or clone the full CobaltKey repository before running the build script."
        )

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
            zip_path = INSTALLER_DIR / f"CobaltKey-{VERSION}-win64-portable.zip"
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
            if not built_setup.is_file() or built_setup.stat().st_size <= 0:
                raise RuntimeError("Inno Setup finished but expected installer executable was not found or is empty.")

            final_setup = INSTALLER_DIR / built_setup.name
            tmp_target = INSTALLER_DIR / f".{built_setup.name}.tmp"
            try:
                shutil.move(str(built_setup), str(tmp_target))
                os.replace(tmp_target, final_setup)
            finally:
                if tmp_target.exists():
                    tmp_target.unlink()

            if not final_setup.is_file() or final_setup.stat().st_size <= 0:
                raise RuntimeError(f"Failed to verify moved installer at {final_setup}.")
            outputs.append(final_setup)

    if final_setup is not None:
        _cleanup_windows_dir(final_setup)

    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Build CobaltKey standalone installers.")
    parser.add_argument("--zip", "--portable-zip", dest="portable_zip", action="store_true", help="Also build portable zip")
    parser.add_argument("--no-zip", action="store_true", help="Skip portable zip generation (default)")
    parser.add_argument("--no-installer", action="store_true", help="Skip Inno Setup installer")
    args = parser.parse_args()

    system = platform.system()
    if system == "Windows":
        built = build_windows(
            portable_zip=bool(args.portable_zip and not args.no_zip),
            installer=not args.no_installer,
        )
        for path in built:
            print(f"Built artifact: {path}")
        return 0

    print(
        f"Use installer/macos/build_dmg.sh on macOS or installer/linux/build_linux.sh on Linux (current OS: {system})."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
