"""Safe local logging configuration that prevents secret leakage."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.utils.paths import get_log_dir, get_log_file_path
from src.utils.security import ensure_secure_directory, restrict_path_permissions

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(?i)(password|passwd|master_pwd|account_password|backup_password|secret|key_hex|pragma\s+key|fernet|cipher_key|verifier|kdf_salt)"
    r"\s*[:=]\s*[^\s,;]+"
)


class SensitiveDataFilter(logging.Filter):
    """Sanitize accidental secret-like key=value patterns before writing logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SENSITIVE_KEY_PATTERN.sub(r"\1=[REDACTED]", record.msg)
        if record.args:
            sanitized = []
            for arg in record.args if isinstance(record.args, tuple) else (record.args,):
                if isinstance(arg, str):
                    sanitized.append(_SENSITIVE_KEY_PATTERN.sub(r"\1=[REDACTED]", arg))
                else:
                    sanitized.append(arg)
            record.args = tuple(sanitized)
        return True


def configure_logging(data_dir: Path, level: int = logging.INFO) -> Path:
    """Configure rotating file logging inside the local app data directory."""
    ensure_secure_directory(get_log_dir(data_dir))
    log_file = get_log_file_path(data_dir)

    root_logger = logging.getLogger("cobaltkey")
    root_logger.setLevel(level)
    root_logger.propagate = False

    # Avoid duplicate handlers on repeated initialization (e.g. tests or restarts)
    for existing in list(root_logger.handlers):
        existing.close()
        root_logger.removeHandler(existing)

    handler = RotatingFileHandler(
        log_file,
        maxBytes=1_048_576,
        backupCount=3,
        encoding="utf-8",
    )
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    handler.setFormatter(formatter)
    handler.addFilter(SensitiveDataFilter())
    root_logger.addHandler(handler)

    if log_file.exists():
        restrict_path_permissions(log_file, is_dir=False)

    return log_file
