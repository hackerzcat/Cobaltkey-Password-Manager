"""Clean release packaging orchestrator for CobaltKey.

Builds standalone Windows binaries in an isolated temporary directory so `build/` and
`dist/` never clutter the project root, moves the verified installer executable into
the repository's parent directory, and deletes the downloaded CobaltKey repository
folder only after verifying the moved installer.
"""

from __future__ import annotations

import argparse
import gc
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

SCRIPT_PATH = Path(__file__).resolve()
WINDOWS_DIR = SCRIPT_PATH.parent
INSTALLER_DIR = WINDOWS_DIR.parent
ROOT = INSTALLER_DIR.parent
REPO_PARENT = ROOT.parent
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


def _is_reparse_or_symlink(path: Path) -> bool:
    """Return True if *path* is a symlink or Windows NTFS junction/reparse point."""
    if path.is_symlink():
        return True
    if os.name == "nt":
        try:
            attrs = path.lstat().st_file_attributes
            return bool(attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        except OSError:
            return False
    return False


def _protected_paths() -> set[Path]:
    """Return resolved user and system directories that must never be deleted."""
    protected: set[Path] = set()
    try:
        home = Path.home().resolve()
        protected.add(home)
        for sub in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music"):
            protected.add((home / sub).resolve())
    except RuntimeError:
        pass

    for env_var in (
        "USERPROFILE",
        "PUBLIC",
        "ALLUSERSPROFILE",
        "PROGRAMDATA",
        "ProgramFiles",
        "ProgramFiles(x86)",
        "SystemRoot",
        "WINDIR",
        "APPDATA",
        "LOCALAPPDATA",
        "TEMP",
        "TMP",
    ):
        val = os.environ.get(env_var)
        if val:
            protected.add(Path(val).resolve())
    return protected


def _validate_repo_and_destination() -> tuple[Path, Path, Path, Path]:
    """Identify and validate absolute repository and parent destination paths."""
    script_resolved = Path(__file__).resolve()
    win_resolved = script_resolved.parent
    installer_resolved = win_resolved.parent
    root_resolved = installer_resolved.parent
    parent_resolved = root_resolved.parent

    if not all(p.is_absolute() for p in (win_resolved, installer_resolved, root_resolved, parent_resolved)):
        raise RuntimeError("Repository paths could not be resolved to absolute paths.")

    if win_resolved.name != "windows" or installer_resolved.name != "installer":
        raise RuntimeError(
            f"Refusing cleanup: unexpected script location ({script_resolved}); "
            "expected .../installer/windows/build_release.py."
        )

    if root_resolved == parent_resolved or (
        root_resolved.anchor and root_resolved == Path(root_resolved.anchor).resolve()
    ):
        raise RuntimeError(f"Refusing cleanup: repository root cannot be a filesystem root ({root_resolved}).")

    if root_resolved in _protected_paths():
        raise RuntimeError(
            f"Refusing cleanup: repository root resolved to a protected directory ({root_resolved})."
        )

    if not parent_resolved.is_dir():
        raise RuntimeError(f"Refusing cleanup: destination parent directory does not exist ({parent_resolved}).")

    if parent_resolved == root_resolved or root_resolved in parent_resolved.parents:
        raise RuntimeError(
            f"Refusing cleanup: destination directory ({parent_resolved}) is inside repository ({root_resolved})."
        )

    expected_markers = (
        root_resolved / "src" / "main.py",
        root_resolved / "requirements.txt",
        win_resolved / "CobaltKey.spec",
        win_resolved / "setup.iss",
    )
    missing = [str(p) for p in expected_markers if not p.is_file()]
    if missing:
        raise RuntimeError(
            "Refusing cleanup: could not verify CobaltKey repository root (missing expected files: "
            + ", ".join(missing)
            + ")."
        )

    return win_resolved, installer_resolved, root_resolved, parent_resolved


def _remove_tree_safe(root: Path) -> list[tuple[Path, str]]:
    """Recursively delete *root* bottom-up without following symlinks or junctions."""
    locked: list[tuple[Path, str]] = []

    def _unlink_with_retry(path: Path) -> None:
        for attempt in range(3):
            try:
                if path.is_symlink() or not path.exists():
                    path.unlink(missing_ok=True)
                    return
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
                path.unlink()
                return
            except PermissionError as exc:
                if attempt == 2:
                    locked.append((path, str(exc)))
                else:
                    time.sleep(0.2)
            except OSError as exc:
                locked.append((path, str(exc)))
                return

    def _remove_dir(directory: Path) -> None:
        try:
            entries = list(directory.iterdir())
        except OSError as exc:
            locked.append((directory, str(exc)))
            return

        for entry in entries:
            if _is_reparse_or_symlink(entry):
                try:
                    if entry.is_dir():
                        entry.rmdir()
                    else:
                        _unlink_with_retry(entry)
                except OSError:
                    _unlink_with_retry(entry)
            elif entry.is_dir():
                _remove_dir(entry)
            else:
                _unlink_with_retry(entry)

        for attempt in range(3):
            try:
                os.chmod(directory, stat.S_IWRITE | stat.S_IREAD)
                directory.rmdir()
                return
            except PermissionError as exc:
                if attempt == 2:
                    locked.append((directory, str(exc)))
                else:
                    time.sleep(0.2)
            except OSError as exc:
                locked.append((directory, str(exc)))
                return

    _remove_dir(root)
    return locked


def _cleanup_repository_dir(verified_exe: Path) -> None:
    """Delete the downloaded CobaltKey repository only after verifying the moved installer."""
    _win_resolved, _installer_resolved, root_resolved, parent_resolved = _validate_repo_and_destination()
    exe_resolved = verified_exe.resolve()

    if not exe_resolved.is_file() or exe_resolved.stat().st_size <= 0:
        raise RuntimeError(f"Refusing cleanup: verified installer missing or empty: {exe_resolved}")
    if exe_resolved.parent != parent_resolved:
        raise RuntimeError(
            f"Refusing cleanup: installer is not in parent directory {parent_resolved}: {exe_resolved}"
        )
    if exe_resolved == root_resolved or root_resolved in exe_resolved.parents:
        raise RuntimeError(
            f"Refusing cleanup: installer is still inside repository {root_resolved}: {exe_resolved}"
        )

    gc.collect()
    cwd = Path.cwd().resolve()
    if cwd == root_resolved or root_resolved in cwd.parents:
        os.chdir(str(parent_resolved))

    print(f"Removing downloaded CobaltKey repository folder: {root_resolved}")
    locked_items = _remove_tree_safe(root_resolved)

    if not root_resolved.exists():
        print(f"Repository cleanup complete. Removed: {root_resolved}")
        print(f"Installer is ready at: {exe_resolved}")
        return

    print(
        f"Note: Removed repository files, but {len(locked_items)} item(s) could not be deleted "
        "because they are currently locked by an active shell or Python process:"
    )
    for locked_path, reason in locked_items[:5]:
        print(f"  - {locked_path}: {reason}")
    print(f"Change directory out of {root_resolved} (cd ..) and remove any remaining empty folder manually.")
    print(f"Installer is safe and ready at: {exe_resolved}")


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

    output_dir = REPO_PARENT if installer else INSTALLER_DIR
    if installer:
        _validate_repo_and_destination()

    print(f"Building CobaltKey for Windows from repository: {ROOT}")
    print(f"Installer output directory: {output_dir}")

    with tempfile.TemporaryDirectory(prefix="cobaltkey_win_build_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        work_dir = tmp_root / "work"
        dist_dir = tmp_root / "dist"

        print("Step 1/4: Packaging CobaltKey executable with PyInstaller...")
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
            zip_path = output_dir / f"CobaltKey-{VERSION}-win64-portable.zip"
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
            print("Step 2/4: Compiling Windows installer with Inno Setup...")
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

            print(f"Step 3/4: Moving installer outside repository to {REPO_PARENT}...")
            final_setup = REPO_PARENT / built_setup.name
            tmp_target = REPO_PARENT / f".{built_setup.name}.tmp"
            try:
                shutil.move(str(built_setup), str(tmp_target))
                os.replace(tmp_target, final_setup)
            finally:
                if tmp_target.exists():
                    tmp_target.unlink()

            if not final_setup.is_file() or final_setup.stat().st_size <= 0:
                raise RuntimeError(f"Failed to verify moved installer at {final_setup}.")
            print(f"Verified installer: {final_setup} ({final_setup.stat().st_size:,} bytes)")
            outputs.append(final_setup)

    if final_setup is not None:
        print("Step 4/4: Cleaning up downloaded repository folder...")
        _cleanup_repository_dir(final_setup)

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
