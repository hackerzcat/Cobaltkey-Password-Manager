"""Verify that a compiled CobaltKey native binary launches cleanly in isolation."""

from __future__ import annotations

import argparse
import os
import platform
import re
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 5.0
MAX_LOG_TAIL_CHARS = 2000
MAX_SUPPORTED_GLIBC = (2, 35)
_ELF_MAGIC = b"\x7fELF"
_SHT_GNU_VERNEED = 0x6FFFFFFE
_GLIBC_VERSION_RE = re.compile(r"^GLIBC_(\d+)\.(\d+)(?:\.(\d+))?$")
_LINUX_NATIVE_ERROR_RE = re.compile(
    r"(undefined symbol:|Failed to load module:|libgvfs|GLIBC_\d+\.\d+.*not found)",
    re.IGNORECASE,
)


def _read_tail(path: Path, max_chars: int = MAX_LOG_TAIL_CHARS) -> str:
    if not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    if len(text) <= max_chars:
        return text
    return "...(truncated)\n" + text[-max_chars:]


def _read_cstr(buf: bytes, offset: int) -> str:
    if offset < 0 or offset >= len(buf):
        return ""
    end = buf.find(b"\x00", offset)
    if end == -1:
        end = len(buf)
    return buf[offset:end].decode("ascii", errors="replace")


def parse_glibc_version_tag(tag: str) -> tuple[int, int, int] | None:
    """Parse a `GLIBC_X.Y[.Z]` symbol version tag into a comparable 3-tuple."""
    match = _GLIBC_VERSION_RE.match(tag.strip())
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3) or 0)
    return (major, minor, patch)


def inspect_elf_glibc_versions(elf_path: Path) -> list[str]:
    """Return all unique `GLIBC_*` version requirements declared in an ELF binary/library."""
    try:
        with elf_path.open("rb") as fh:
            ident = fh.read(64)
            if len(ident) < 52 or ident[:4] != _ELF_MAGIC:
                return []
            data = ident + fh.read()
    except OSError:
        return []

    ei_class = data[4]
    ei_data = data[5]
    endian = "<" if ei_data == 1 else ">" if ei_data == 2 else ""
    if not endian:
        return []

    if ei_class == 2:  # ELFCLASS64
        if len(data) < 64:
            return []
        e_shoff = struct.unpack_from(f"{endian}Q", data, 40)[0]
        e_shentsize, e_shnum = struct.unpack_from(f"{endian}HH", data, 58)
        sh_fmt = f"{endian}IIQQQQIIQQ"
    elif ei_class == 1:  # ELFCLASS32
        e_shoff = struct.unpack_from(f"{endian}I", data, 32)[0]
        e_shentsize, e_shnum = struct.unpack_from(f"{endian}HH", data, 46)
        sh_fmt = f"{endian}IIIIIIIIII"
    else:
        return []

    if e_shoff == 0 or e_shnum == 0 or e_shentsize < struct.calcsize(sh_fmt):
        return []

    sections: list[tuple[int, int, int, int]] = []
    for idx in range(e_shnum):
        off = e_shoff + idx * e_shentsize
        if off + e_shentsize > len(data):
            break
        fields = struct.unpack_from(sh_fmt, data, off)
        sh_type = fields[1]
        sh_offset = fields[4]
        sh_size = fields[5]
        sh_link = fields[6]
        sections.append((sh_type, sh_offset, sh_size, sh_link))

    versions: set[str] = set()
    for sh_type, sh_offset, sh_size, sh_link in sections:
        if sh_type != _SHT_GNU_VERNEED:
            continue
        if sh_link >= len(sections):
            continue
        _, str_off, str_size, _ = sections[sh_link]
        if sh_offset + sh_size > len(data) or str_off + str_size > len(data):
            continue
        strtab = data[str_off : str_off + str_size]

        pos = sh_offset
        end = sh_offset + sh_size
        while pos + 16 <= end:
            _, vn_cnt, _, vn_aux, vn_next = struct.unpack_from(f"{endian}HHIII", data, pos)
            aux_pos = pos + vn_aux
            for _ in range(vn_cnt):
                if aux_pos + 16 > end:
                    break
                _, _, _, vna_name, vna_next = struct.unpack_from(f"{endian}IHHII", data, aux_pos)
                name = _read_cstr(strtab, vna_name)
                if parse_glibc_version_tag(name) is not None:
                    versions.add(name)
                if vna_next == 0:
                    break
                aux_pos += vna_next
            if vn_next == 0:
                break
            pos += vn_next

    return sorted(
        versions,
        key=lambda tag: parse_glibc_version_tag(tag) or (0, 0, 0),
    )


def verify_linux_glibc_compatibility(
    bundle_dir: Path,
    *,
    max_glibc: tuple[int, int] = MAX_SUPPORTED_GLIBC,
) -> None:
    """Fail if any ELF binary or shared library in `bundle_dir` requires GLIBC > `max_glibc`."""
    limit = (max_glibc[0], max_glibc[1], 0)
    violations: list[str] = []

    for item in sorted(bundle_dir.rglob("*")):
        if item.is_symlink() or not item.is_file():
            continue
        rel_posix = item.relative_to(bundle_dir).as_posix().lower()
        if "libgvfs" in item.name.lower() or "gio/modules/" in rel_posix:
            violations.append(
                f"{item.relative_to(bundle_dir)}: forbidden host GIO/GVFS module bundled"
            )
            continue
        tags = inspect_elf_glibc_versions(item)
        incompatible = [
            tag
            for tag in tags
            if (parsed := parse_glibc_version_tag(tag)) is not None and parsed > limit
        ]
        if incompatible:
            rel = item.relative_to(bundle_dir)
            violations.append(f"{rel}: requires {', '.join(incompatible)}")

    if violations:
        max_str = f"{max_glibc[0]}.{max_glibc[1]}"
        raise RuntimeError(
            f"Incompatible GLIBC symbol version(s) detected (max supported: GLIBC_{max_str}):\n  "
            + "\n  ".join(violations)
            + "\nBuild the Linux bundle on Ubuntu 22.04 (GLIBC 2.35) or an equivalent sysroot."
        )


def check_linux_shared_libraries(binary_path: Path) -> None:
    """Fail with a clear report if any required shared library is missing or GLIBC-incompatible on Linux."""
    if platform.system() != "Linux":
        return
    result = subprocess.run(
        ["ldd", str(binary_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"ldd failed on {binary_path} (exit code {result.returncode}): {result.stderr.strip()}"
        )
    missing = [line.strip() for line in result.stdout.splitlines() if "not found" in line]
    if missing:
        raise RuntimeError(
            "Missing shared libraries detected by ldd:\n  " + "\n  ".join(missing)
        )
    verify_linux_glibc_compatibility(binary_path.parent)


def verify_binary_launch(binary_path: Path, *, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> None:
    """Launch the compiled native binary in an isolated data directory and verify startup."""
    resolved = binary_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Compiled native binary not found: {resolved}")

    if platform.system() != "Windows" and not os.access(resolved, os.X_OK):
        raise PermissionError(f"Compiled native binary is not executable: {resolved}")

    check_linux_shared_libraries(resolved)

    with tempfile.TemporaryDirectory(prefix="ck_launch_test_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        data_dir = tmp_root / "data"
        work_dir = tmp_root / "cwd"
        data_dir.mkdir(parents=True, exist_ok=True)
        work_dir.mkdir(parents=True, exist_ok=True)

        stdout_log = tmp_root / "stdout.log"
        stderr_log = tmp_root / "stderr.log"

        env = os.environ.copy()
        env["COBALTKEY_DATA_DIR"] = str(data_dir)
        if platform.system() == "Linux" and not env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY"):
            env.setdefault("QT_QPA_PLATFORM", "offscreen")

        with stdout_log.open("w", encoding="utf-8") as out_fh, stderr_log.open(
            "w", encoding="utf-8"
        ) as err_fh:
            proc = subprocess.Popen(
                [str(resolved)],
                cwd=str(work_dir),
                env=env,
                stdout=out_fh,
                stderr=err_fh,
            )

            deadline = time.monotonic() + timeout_seconds
            early_exit: int | None = None
            while time.monotonic() < deadline:
                early_exit = proc.poll()
                if early_exit is not None:
                    break
                time.sleep(0.25)

            if early_exit is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5.0)

        diag_log = data_dir / ".diag" / ".sys.dat"
        if early_exit is not None:
            details = [f"Native binary exited prematurely with code {early_exit}: {resolved}"]
            stderr_tail = _read_tail(stderr_log)
            stdout_tail = _read_tail(stdout_log)
            diag_tail = _read_tail(diag_log)
            if stderr_tail:
                details.append(f"--- stderr ---\n{stderr_tail}")
            if stdout_tail:
                details.append(f"--- stdout ---\n{stdout_tail}")
            if diag_tail:
                details.append(f"--- runtime diagnostic log ---\n{diag_tail}")
            raise RuntimeError("\n".join(details))

        if not diag_log.is_file():
            stderr_tail = _read_tail(stderr_log)
            raise RuntimeError(
                f"Binary stayed running for {timeout_seconds:.1f}s but did not initialize "
                f"expected runtime log ({diag_log})."
                + (f"\n--- stderr ---\n{stderr_tail}" if stderr_tail else "")
            )

        if platform.system() == "Linux":
            for stream_name, log_path in (("stderr", stderr_log), ("stdout", stdout_log)):
                text = _read_tail(log_path, max_chars=8000)
                if text and _LINUX_NATIVE_ERROR_RE.search(text):
                    raise RuntimeError(
                        f"Native library/GIO/GLib error detected on Linux {stream_name}:\n{text}"
                    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify that a compiled CobaltKey native binary launches cleanly."
    )
    parser.add_argument(
        "--binary",
        type=Path,
        required=True,
        help="Path to the compiled CobaltKey executable.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Seconds the binary must remain running cleanly (default: 5.0).",
    )
    parser.add_argument(
        "--check-glibc-only",
        action="store_true",
        help="Only verify Linux ELF GLIBC compatibility (<= 2.35) without launching the GUI.",
    )
    args = parser.parse_args(argv)

    try:
        if args.check_glibc_only:
            verify_linux_glibc_compatibility(args.binary.resolve().parent)
            print(
                f"[PASS] All ELF binaries and shared libraries in {args.binary.resolve().parent} "
                f"are compatible with GLIBC <= {MAX_SUPPORTED_GLIBC[0]}.{MAX_SUPPORTED_GLIBC[1]}."
            )
            return 0
        verify_binary_launch(args.binary, timeout_seconds=args.timeout)
    except Exception as exc:
        print(f"[FAIL] Native binary launch verification failed:\n{exc}", file=sys.stderr)
        return 1

    print(
        f"[PASS] Native binary launched cleanly on {platform.system()} "
        f"({args.binary}) and initialized runtime diagnostics."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
