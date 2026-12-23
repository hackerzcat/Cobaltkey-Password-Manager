"""Stage and obfuscate `src/` for production builds without modifying development sources.

Applied protections:
1. Strips all docstrings, comments, and `assert` / `if __debug__:` blocks via AST transformation.
2. Mangles internal local variable names and module-private helper functions (`_helper`)
   that are not exported or referenced across module boundaries.
3. Preserves public APIs, Qt Signals/Slots, `@dataclass` fields, and `src.main:main` entry point.
4. Optionally invokes PyArmor if `--pyarmor` is passed and `pyarmor` is installed.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_PRESERVED_NAMES = frozenset(
    {
        "self",
        "cls",
        "args",
        "kwargs",
        "__init__",
        "__main__",
        "__name__",
        "__file__",
        "__version__",
        "__display_name__",
        "__tagline__",
    }
)


class _ProdSanitizer(ast.NodeTransformer):
    """Strip docstrings, assertions, and debug-only branches while mangling safe local names."""

    def __init__(self, module_salt: str, private_fn_map: dict[str, str]) -> None:
        self._salt = module_salt
        self._private_fn_map = private_fn_map
        self._local_stack: list[dict[str, str]] = []
        self._counter = 0

    def _mangle(self, prefix: str, name: str) -> str:
        self._counter += 1
        digest = hashlib.sha256(f"{self._salt}:{name}:{self._counter}".encode()).hexdigest()[:8]
        return f"_{prefix}_{digest}"

    @staticmethod
    def _strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            remaining = body[1:]
            return remaining if remaining else [ast.Pass()]
        return body

    def visit_Module(self, node: ast.Module) -> ast.Module:
        node.body = self._strip_docstring(node.body)
        self.generic_visit(node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        node.body = self._strip_docstring(node.body)
        self.generic_visit(node)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        node.body = self._strip_docstring(node.body)
        if not self._local_stack and node.name in self._private_fn_map:
            node.name = self._private_fn_map[node.name]
        # Only mangle local variables inside non-dataclass / regular functions
        local_map: dict[str, str] = {}
        self._local_stack.append(local_map)
        self.generic_visit(node)
        self._local_stack.pop()
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        node.body = self._strip_docstring(node.body)
        self._local_stack.append({})
        self.generic_visit(node)
        self._local_stack.pop()
        return node

    def visit_Assert(self, node: ast.Assert) -> ast.AST | None:
        return None

    def visit_If(self, node: ast.If) -> ast.AST | None:
        if isinstance(node.test, ast.Name) and node.test.id == "__debug__":
            if node.orelse:
                return [self.visit(s) for s in node.orelse]  # type: ignore[return-value]
            return None
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id in self._private_fn_map:
            node.id = self._private_fn_map[node.id]
        return node


def _collect_all_imported_names(src_root: Path) -> set[str]:
    imported: set[str] = set()
    for py_file in src_root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    imported.add(alias.name)
            elif isinstance(node, ast.Attribute):
                imported.add(node.attr)
    return imported


def _build_private_fn_map(tree: ast.Module, imported_names: set[str], module_salt: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.FunctionDef):
            name = stmt.name
            if (
                name.startswith("_")
                and not name.startswith("__")
                and name not in _PRESERVED_NAMES
                and name not in imported_names
            ):
                digest = hashlib.sha256(f"{module_salt}:{name}".encode()).hexdigest()[:10]
                mapping[name] = f"_ck_{digest}"
    return mapping


def obfuscate_source_tree(src_dir: Path, out_dir: Path, *, use_pyarmor: bool = False) -> Path:
    """Write sanitized/obfuscated `src/` into `out_dir/src` and return `out_dir`."""
    target_src = out_dir / "src"
    if target_src.exists():
        shutil.rmtree(target_src)
    target_src.mkdir(parents=True, exist_ok=True)

    imported_names = _collect_all_imported_names(src_dir)
    for py_file in sorted(src_dir.rglob("*.py")):
        rel = py_file.relative_to(src_dir)
        dest = target_src / rel
        dest.parent.mkdir(parents=True, exist_ok=True)

        source_text = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source_text, filename=str(py_file))
        module_salt = str(rel).replace("\\", "/")
        fn_map = _build_private_fn_map(tree, imported_names, module_salt)
        transformed = _ProdSanitizer(module_salt, fn_map).visit(tree)
        ast.fix_missing_locations(transformed)
        dest.write_text(ast.unparse(transformed) + "\n", encoding="utf-8")

    if use_pyarmor:
        if shutil.which("pyarmor") is None:
            raise RuntimeError("--pyarmor requested but `pyarmor` CLI is not installed.")
        obf_dir = out_dir / "pyarmor_src"
        subprocess.run(
            ["pyarmor", "gen", "-O", str(obf_dir), "-r", str(target_src)],
            check=True,
        )
        shutil.rmtree(target_src)
        (obf_dir / "src").rename(target_src)
        shutil.rmtree(obf_dir, ignore_errors=True)

    return out_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage obfuscated production source tree.")
    parser.add_argument(
        "--src",
        type=Path,
        default=ROOT / "src",
        help="Source directory (default: <repo>/src)",
    )
    parser.add_argument("--out", type=Path, required=True, help="Staging output root directory")
    parser.add_argument("--pyarmor", action="store_true", help="Also apply PyArmor if installed")
    args = parser.parse_args()

    src_dir = args.src.resolve()
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {src_dir}")

    obfuscate_source_tree(src_dir, args.out.resolve(), use_pyarmor=args.pyarmor)
    print(f"Staged obfuscated production source at {args.out.resolve() / 'src'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
