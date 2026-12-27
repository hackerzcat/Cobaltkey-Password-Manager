"""Tests for Linux Debian packaging configuration and path resolution."""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from build_scripts.linux.build_deb import assemble_deb_tree
from build_scripts.verify_binary_launch import (
    inspect_elf_glibc_versions,
    verify_linux_glibc_compatibility,
)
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
    gio_modules_dir = deb_root / "opt" / "cobaltkey" / "_internal" / "gio_modules"
    assert gio_modules_dir.is_dir()
    assert list(gio_modules_dir.iterdir()) == []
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
    assert "libc6 (>= 2.35)" in control_text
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


def _build_minimal_elf_with_verneed(glibc_tags: list[str]) -> bytes:
    """Construct a minimal valid ELF64 little-endian binary with SHT_GNU_verneed entries."""
    # String table: \x00 + libname\x00 + tag1\x00 + ...
    strtab = bytearray(b"\x00libc.so.6\x00")
    tag_offsets: list[int] = []
    for tag in glibc_tags:
        tag_offsets.append(len(strtab))
        strtab.extend(tag.encode("ascii") + b"\x00")

    # Build Verneed (16 bytes) + N * Vernaux (16 bytes each)
    verneed = struct.pack("<HHIII", 1, len(tag_offsets), 1, 16, 0)
    vernaux = bytearray()
    for idx, name_off in enumerate(tag_offsets):
        vna_next = 16 if idx + 1 < len(tag_offsets) else 0
        vernaux.extend(struct.pack("<IHHII", 0, 0, idx + 2, name_off, vna_next))
    verneed_sec = verneed + bytes(vernaux)

    ehdr_size = 64
    shdr_size = 64
    strtab_off = ehdr_size
    verneed_off = strtab_off + len(strtab)
    shoff = verneed_off + len(verneed_sec)

    e_ident = b"\x7fELF" + bytes([2, 1, 1, 0]) + b"\x00" * 8
    ehdr = e_ident + struct.pack(
        "<HHIQQQIHHHHHH",
        3,  # ET_DYN
        62,  # EM_X86_64
        1,  # EV_CURRENT
        0,
        0,
        shoff,
        0,
        ehdr_size,
        0,
        0,
        shdr_size,
        3,  # 3 sections: NULL, .dynstr, .gnu.version_r
        0,
    )

    sh_null = struct.pack("<IIQQQQIIQQ", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    sh_strtab = struct.pack("<IIQQQQIIQQ", 0, 3, 0, 0, strtab_off, len(strtab), 0, 0, 1, 0)
    sh_verneed = struct.pack(
        "<IIQQQQIIQQ", 0, 0x6FFFFFFE, 0, 0, verneed_off, len(verneed_sec), 1, 1, 4, 0
    )
    return ehdr + bytes(strtab) + verneed_sec + sh_null + sh_strtab + sh_verneed


def test_elf_glibc_compatibility_check_accepts_2_35_and_rejects_2_43(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "CobaltKey-Linux"
    internal_dir = bundle_dir / "_internal"
    internal_dir.mkdir(parents=True)

    compat_lib = internal_dir / "libcompatible.so"
    compat_lib.write_bytes(_build_minimal_elf_with_verneed(["GLIBC_2.17", "GLIBC_2.35"]))
    assert inspect_elf_glibc_versions(compat_lib) == ["GLIBC_2.17", "GLIBC_2.35"]
    verify_linux_glibc_compatibility(bundle_dir)

    incompat_lib = internal_dir / "libglib-2.0.so.0"
    incompat_lib.write_bytes(_build_minimal_elf_with_verneed(["GLIBC_2.34", "GLIBC_2.43"]))
    with pytest.raises(RuntimeError, match=r"libglib-2\.0\.so\.0.*GLIBC_2\.43"):
        verify_linux_glibc_compatibility(bundle_dir)


def test_linux_release_workflows_target_ubuntu_22_04() -> None:
    build_yml = (ROOT / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8")
    linux_section = build_yml.split("build-linux:")[1].split("release:")[0]
    assert "runs-on: ubuntu-22.04" in linux_section
    assert "ubuntu-latest" not in linux_section
    assert "--check-glibc-only" in linux_section

    deb_yml = (ROOT / ".github" / "workflows" / "build-linux-deb.yml").read_text(encoding="utf-8")
    assert "runs-on: ubuntu-22.04" in deb_yml
    assert "--check-glibc-only" in deb_yml

    tests_yml = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    native_section = tests_yml.split("native-binary-launch:")[1]
    assert "ubuntu-22.04" in native_section


def test_linux_spec_registers_gio_rthook_and_excludes_gvfs() -> None:
    spec_text = (ROOT / "build_scripts" / "linux" / "CobaltKey.spec").read_text(encoding="utf-8")
    assert "rthook_linux_gio.py" in spec_text
    assert "libgvfs" in spec_text
    assert "gio/modules" in spec_text


def test_verify_linux_bundle_rejects_bundled_gvfs_modules(tmp_path: Path) -> None:
    bundle_dir = tmp_path / "CobaltKey-Linux"
    gvfs_dir = bundle_dir / "_internal" / "gio" / "modules"
    gvfs_dir.mkdir(parents=True)
    (gvfs_dir / "libgvfsdbus.so").write_bytes(_build_minimal_elf_with_verneed(["GLIBC_2.35"]))

    with pytest.raises(RuntimeError, match=r"forbidden host GIO/GVFS module bundled"):
        verify_linux_glibc_compatibility(bundle_dir)


def test_linux_gio_isolation_runtime_hook_and_main_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os
    from build_scripts.linux import rthook_linux_gio
    from src import main as app_main

    meipass = tmp_path / "_internal"
    gio_dir = meipass / "gio_modules"
    gio_dir.mkdir(parents=True)

    # Non-Linux or non-frozen must be a no-op
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert app_main.configure_linux_runtime_env() is False

    # Frozen Linux must isolate GIO_MODULE_DIR, clear GIO_EXTRA_MODULES, and set GIO_USE_VFS=local
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass), raising=False)
    monkeypatch.setenv("GIO_EXTRA_MODULES", "/usr/lib/x86_64-linux-gnu/gio/modules")
    monkeypatch.delenv("GIO_MODULE_DIR", raising=False)
    monkeypatch.delenv("GIO_USE_VFS", raising=False)
    monkeypatch.delenv("GVFS_DISABLE_FUSE", raising=False)

    rthook_linux_gio._isolate_linux_gio_modules()
    assert os.environ["GIO_MODULE_DIR"] == str(gio_dir)
    assert "GIO_EXTRA_MODULES" not in os.environ
    assert os.environ["GIO_USE_VFS"] == "local"
    assert os.environ["GVFS_DISABLE_FUSE"] == "1"

    monkeypatch.setenv("GIO_EXTRA_MODULES", "/some/system/gio")
    assert app_main.configure_linux_runtime_env() is True
    assert os.environ["GIO_MODULE_DIR"] == str(gio_dir)
    assert "GIO_EXTRA_MODULES" not in os.environ
