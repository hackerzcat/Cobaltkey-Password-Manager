"""Verify that a compiled CobaltKey native binary launches cleanly in isolation."""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 5.0
MAX_LOG_TAIL_CHARS = 2000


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


def check_linux_shared_libraries(binary_path: Path) -> None:
    """Fail with a clear report if any required shared library is missing on Linux."""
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
    args = parser.parse_args(argv)

    try:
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
