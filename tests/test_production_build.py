"""Tests for production source obfuscation and bundle verification."""

from __future__ import annotations

import ast
from pathlib import Path

from build_scripts.windows.build_production import verify_production_bundle
from build_scripts.prepare_prod_src import obfuscate_source_tree


def test_obfuscate_source_tree_strips_docstrings_comments_and_mangles_private_helpers(
    tmp_path: Path,
) -> None:
    out_dir = tmp_path / "staged"
    obfuscate_source_tree(Path("src"), out_dir)

    staged_main = out_dir / "src" / "main.py"
    assert staged_main.exists()
    text = staged_main.read_text(encoding="utf-8")

    # Docstrings and comments stripped
    assert "Application entry point and safe storage migration" not in text
    assert "# Only remove old sensitive files" not in text
    # Private single-file helper mangled
    assert "_copy_and_verify_file" not in text
    assert "_ck_" in text
    # Public entrypoint preserved
    tree = ast.parse(text)
    fn_names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert "main" in fn_names
    assert "run_app" in fn_names


def test_verify_production_bundle_rejects_leaked_sources(tmp_path: Path) -> None:
    import pytest

    clean_dist = tmp_path / "clean_dist"
    (clean_dist / "CobaltKey").mkdir(parents=True)
    (clean_dist / "CobaltKey" / "CobaltKey.exe").write_bytes(b"MZ")
    verify_production_bundle(clean_dist)

    bad_dist = tmp_path / "bad_dist"
    (bad_dist / "CobaltKey" / "src").mkdir(parents=True)
    (bad_dist / "CobaltKey" / "src" / "main.py").write_text("print(1)", encoding="utf-8")
    with pytest.raises(AssertionError):
        verify_production_bundle(bad_dist)
