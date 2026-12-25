"""Build and verify an obfuscated CobaltKey production bundle."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build_scripts.prepare_prod_src import obfuscate_source_tree  # noqa: E402


def _spec_for_platform() -> Path:
    system = platform.system()
    if system == "Windows":
        return ROOT / "installer" / "windows_installer" / "CobaltKey.spec"
    if system == "Darwin":
        return ROOT / "installer" / "macos_installer" / "CobaltKey.spec"
    return ROOT / "installer" / "linux_installer" / "CobaltKey.spec"


def verify_production_bundle(dist_dir: Path) -> None:
    """Verify no project .py sources, tests, or dev artifacts exist in the production output."""
    forbidden_dirs = {"tests", "docs", ".git", "build_scripts", "__pycache__"}
    leaked_py: list[Path] = []
    leaked_dirs: list[Path] = []

    for item in dist_dir.rglob("*"):
        if item.is_dir() and item.name in forbidden_dirs:
            leaked_dirs.append(item)
        elif item.is_file() and item.suffix == ".py":
            rel_str = str(item.relative_to(dist_dir)).replace("\\", "/")
            if "/src/" in f"/{rel_str}" or "/tests/" in f"/{rel_str}" or rel_str.startswith("src/"):
                leaked_py.append(item)

    if leaked_dirs:
        raise AssertionError(f"Forbidden dev/test directories found in dist: {leaked_dirs}")
    if leaked_py:
        raise AssertionError(f"Uncompiled project .py files found in dist: {leaked_py}")


def build_production(out_dir: Path, *, use_pyarmor: bool = False) -> Path:
    spec_path = _spec_for_platform()
    if not spec_path.exists():
        raise FileNotFoundError(f"PyInstaller spec not found: {spec_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ck_prod_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        prod_src_root = tmp_root / "prod_src"
        obfuscate_source_tree(ROOT / "src", prod_src_root, use_pyarmor=use_pyarmor)

        env = os.environ.copy()
        env["COBALTKEY_PROD_SRC"] = str(prod_src_root)
        env["PYTHONOPTIMIZE"] = "2"

        work_dir = tmp_root / "work"
        dist_dir = tmp_root / "dist"
        subprocess.run(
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
            cwd=str(ROOT),
            env=env,
            check=True,
        )

        verify_production_bundle(dist_dir)

        bundle_dirs = [p for p in dist_dir.iterdir() if p.is_dir()]
        if not bundle_dirs:
            raise RuntimeError("PyInstaller produced no output bundle directory.")
        final_target = out_dir / bundle_dirs[0].name
        if final_target.exists():
            shutil.rmtree(final_target)
        shutil.copytree(bundle_dirs[0], final_target, symlinks=True)
        return final_target


def main() -> int:
    parser = argparse.ArgumentParser(description="Build obfuscated CobaltKey production bundle.")
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "dist" / "production",
        help="Output directory for verified production bundle",
    )
    parser.add_argument("--pyarmor", action="store_true", help="Enable PyArmor layer if installed")
    args = parser.parse_args()

    bundle_path = build_production(args.out.resolve(), use_pyarmor=args.pyarmor)
    print(f"Verified production bundle created at: {bundle_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
