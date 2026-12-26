"""Tests for Linux Debian packaging configuration and path resolution."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from build_scripts.linux.build_deb import assemble_deb_tree
from src.__init__ import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_no_linux_bash_installer_exists() -> None:
    linux_dir = ROOT / "installer" / "linux_installer"
    assert not (linux_dir / "build_linux.sh").exists()
    assert list(linux_dir.glob("*.sh")) == []
    assert list(linux_dir.glob("*.py")) == []


def test_prepare_prod_src_works_from_arbitrary_cwd(tmp_path: Path) -> None:
    """Running prepare_prod_src.py from outside repo root resolves <repo>/src cleanly."""
    out_dir = tmp_path / "staged_out"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "build_scripts" / "prepare_prod_src.py"),
            "--out",
            str(out_dir),
        ],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    )
    assert (out_dir / "src" / "main.py").is_file()
    assert "Staged obfuscated production source" in result.stdout


def test_linux_spec_resolves_repo_root() -> None:
    spec_text = (ROOT / "build_scripts" / "linux" / "CobaltKey.spec").read_text(encoding="utf-8")
    assert "Path(SPECPATH).resolve().parents[1]" in spec_text
    for required_import in ("sqlcipher3.dbapi2", "argon2", "_argon2_cffi_bindings", "PySide6.QtSvg"):
        assert required_import in spec_text


def test_desktop_entry_format_and_line_endings() -> None:
    desktop_path = ROOT / "build_scripts" / "linux" / "cobaltkey.desktop"
    raw = desktop_path.read_bytes()
    assert b"\r" not in raw, "cobaltkey.desktop must use LF line endings"

    text = raw.decode("utf-8")
    for expected in (
        "[Desktop Entry]",
        "Type=Application",
        "Name=CobaltKey",
        "Exec=cobaltkey",
        "Icon=cobaltkey",
        "Terminal=false",
        "Categories=Utility;Security;",
    ):
        assert expected in text


def test_assemble_deb_tree_layout_and_metadata(tmp_path: Path) -> None:
    mock_bundle = tmp_path / "CobaltKey-Linux"
    mock_bundle.mkdir()
    (mock_bundle / "CobaltKey").write_bytes(b"\x7fELF")

    deb_root = assemble_deb_tree(mock_bundle, tmp_path / "deb_pkg")

    assert (deb_root / "opt" / "cobaltkey" / "CobaltKey").is_file()
    assert (deb_root / "usr" / "share" / "applications" / "cobaltkey.desktop").is_file()
    assert (deb_root / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps" / "cobaltkey.png").is_file()
    assert (deb_root / "usr" / "share" / "pixmaps" / "cobaltkey.png").is_file()

    control_raw = (deb_root / "DEBIAN" / "control").read_bytes()
    assert b"\r" not in control_raw
    control_text = control_raw.decode("utf-8")
    assert "Package: cobaltkey\n" in control_text
    assert f"Version: {__version__}\n" in control_text
    assert "Architecture: amd64\n" in control_text
    assert "Depends: " in control_text
    assert "Installed-Size: " in control_text

    for script_name in ("postinst", "postrm"):
        raw = (deb_root / "DEBIAN" / script_name).read_bytes()
        assert b"\r" not in raw
        assert "rm -rf" not in raw.decode("utf-8")


def test_version_consistency_and_no_obsolete_references() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == __version__

    expected_deb = f"cobaltkey_{__version__}_amd64.deb"
    for doc_rel in ("README.md", "docs/INSTALLATION.md"):
        content = (ROOT / doc_rel).read_text(encoding="utf-8")
        assert expected_deb in content
        assert "build_linux.sh" not in content

    workflow = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    assert "build_linux.sh" not in workflow
    assert "python build_scripts/linux/build_deb.py" in workflow


def test_build_deb_runs_from_any_cwd(tmp_path: Path) -> None:
    """Invoking build_scripts/linux/build_deb.py works from repo root, Downloads, or arbitrary dirs."""
    downloads_dir = tmp_path / "Downloads"
    arbitrary_dir = tmp_path / "other" / "nested"
    downloads_dir.mkdir(parents=True)
    arbitrary_dir.mkdir(parents=True)

    script = ROOT / "build_scripts" / "linux" / "build_deb.py"
    for cwd in (ROOT, downloads_dir, arbitrary_dir):
        result = subprocess.run(
            [sys.executable, str(script), "--help"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            check=True,
        )
        assert "Build the CobaltKey Linux .deb installer package." in result.stdout


def test_build_deb_reports_clear_error_when_outside_repo(tmp_path: Path) -> None:
    """Copying build_deb.py outside the repo shows an actionable error without a traceback."""
    downloads_dir = tmp_path / "Downloads"
    downloads_dir.mkdir()
    copied_script = downloads_dir / "build_deb.py"
    shutil.copy2(ROOT / "build_scripts" / "linux" / "build_deb.py", copied_script)

    result = subprocess.run(
        [sys.executable, str(copied_script)],
        cwd=str(downloads_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert "ModuleNotFoundError" not in result.stderr
    assert "build_scripts/windows/build_production.py" in result.stderr
