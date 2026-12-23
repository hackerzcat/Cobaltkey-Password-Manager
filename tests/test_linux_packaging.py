"""Tests for Linux Debian packaging configuration and path resolution."""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

from src.__init__ import __version__

ROOT = Path(__file__).resolve().parents[1]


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
    spec_text = (ROOT / "linux_installer" / "CobaltKey.spec").read_text(encoding="utf-8")
    assert "Path(SPECPATH).resolve().parent" in spec_text
    assert "parents[1]" not in spec_text
    for required_import in ("sqlcipher3.dbapi2", "argon2", "_argon2_cffi_bindings", "PySide6.QtSvg"):
        assert required_import in spec_text


def test_desktop_entry_format_and_line_endings() -> None:
    desktop_path = ROOT / "linux_installer" / "cobaltkey.desktop"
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


def test_build_linux_script_structure_and_line_endings() -> None:
    script_path = ROOT / "linux_installer" / "build_linux.sh"
    raw = script_path.read_bytes()
    assert b"\r" not in raw, "build_linux.sh must use LF line endings"

    text = raw.decode("utf-8")
    assert "/home/mint" not in text
    assert 'ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"' in text
    assert '"$ROOT_DIR/build_scripts/build_production.py"' in text
    assert 'PKG_NAME="cobaltkey"' in text
    assert "${PKG_NAME}_${APP_VERSION}_${ARCH}.deb" in text
    assert "Depends:" in text
    assert "/usr/share/applications/cobaltkey.desktop" in text
    assert "/usr/bin/cobaltkey" in text
    assert "DEBIAN/postinst" in text
    assert "DEBIAN/postrm" in text
    assert "rm -rf" not in text.split("DEBIAN/postrm", 1)[1]


def test_version_consistency_with_pyproject_and_docs() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == __version__

    expected_deb = f"cobaltkey_{__version__}_amd64.deb"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    install_doc = (ROOT / "docs" / "INSTALLATION.md").read_text(encoding="utf-8")
    assert expected_deb in readme
    assert expected_deb in install_doc
    assert "build_linux.sh" not in re.search(
        r"### Linux Installation.*?(?=\n---|\n## )", readme, re.DOTALL
    ).group(0)
