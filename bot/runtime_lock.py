"""Single-writer process lock for the SQLite-backed bot runtime.

The control-message lifecycle uses an in-process per-chat lock. That is sufficient
only when one bot process owns the database. ``start.sh`` already execs a single
``main.py``, but the platform could accidentally start a second copy. This module
makes the documented single-writer constraint enforceable without adding a service:
the first process holds an OS advisory lock on a sidecar file next to ``DB_PATH``
for its lifetime; a second process fails fast instead of racing control-message
state.
"""
from __future__ import annotations

import fcntl
import os
from pathlib import Path


class WriterLockError(RuntimeError):
    """Raised when another process already owns the single-writer lock."""


class ProcessWriterLock:
    """An advisory ``flock`` held until ``release`` or process exit."""

    def __init__(self, fd: int, path: Path) -> None:
        self._fd = fd
        self.path = path
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        try:
            fcntl.flock(self._fd, fcntl.LOCK_UN)
        finally:
            os.close(self._fd)

    def __enter__(self) -> "ProcessWriterLock":
        return self

    def __exit__(self, *_exc) -> None:
        self.release()


def lock_path_for_db(db_path: str | Path) -> Path:
    path = Path(db_path)
    return path.with_name(path.name + ".writer.lock")


def acquire_writer_lock(db_path: str | Path) -> ProcessWriterLock:
    """Acquire the single-writer lock for ``db_path`` or raise ``WriterLockError``.

    The lock is advisory and process-scoped: the OS releases it on normal exit or
    crash. The sidecar file is intentionally separate from the SQLite database so
    SQLite's own WAL/locking behavior is untouched.
    """
    path = lock_path_for_db(db_path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError as exc:
        raise WriterLockError(
            f"تعذّر تجهيز قفل الكاتب الواحد ({type(exc).__name__})"
        ) from exc
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(fd)
        raise WriterLockError(
            "فيه عملية بوت تانية شغّالة على نفس قاعدة البيانات — ممنوع التشغيل المزدوج"
        ) from exc
    return ProcessWriterLock(fd, path)
