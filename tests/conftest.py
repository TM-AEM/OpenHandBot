import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _block_external_network(monkeypatch):
    """OHB2-R3: أي اتصال شبكي خارجي من الاختبارات بيفشل فورًا.

    الاختبارات كلها بتستخدم mocks/stubs؛ الحارس ده بيمنع أي تسريب حقيقي لتيليجرام أو
    OpenHands (أو أي مضيف بعيد) حتى لو harness نسي stub. الاتصالات المحلية (loopback)
    مسموحة لأن فيه اختبارات بتشغّل سيرفر محلي.
    """
    import socket

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    loopback = {"127.0.0.1", "::1", "localhost", ""}

    def _check(sock, address):
        if sock.family not in (socket.AF_INET, socket.AF_INET6):
            return  # AF_UNIX وغيرها: مش شبكة خارجية
        host = address[0] if isinstance(address, tuple) else address
        if isinstance(host, str) and host not in loopback:
            raise RuntimeError(
                f"blocked external network access to {host!r} from a test"
            )

    def guarded_connect(self, address):
        _check(self, address)
        return real_connect(self, address)

    def guarded_connect_ex(self, address):
        _check(self, address)
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    yield


@pytest.fixture(autouse=True)
def _close_test_databases():
    """Close every sqlite connection created while the current test runs.

    Unclosed sqlite3 connections are reclaimed by the GC at an arbitrary point,
    which emits ResourceWarning far from the test that leaked the handle. Only
    connections constructed during this test are tracked, so databases owned by
    pre-existing or shared objects are never closed here.
    """
    import sqlite3

    from bot.db import Database

    created = []
    original_init = Database.__init__
    original_connect = sqlite3.connect

    def tracked_init(self, *args, **kwargs):
        # Track before delegating: a constructor that fails after opening the
        # connection (e.g. a rejected PRAGMA) must still have it closed.
        created.append(self)
        original_init(self, *args, **kwargs)

    def tracked_connect(*args, **kwargs):
        conn = original_connect(*args, **kwargs)
        created.append(conn)
        return conn

    # Own patcher, not the shared ``monkeypatch`` fixture: a test calling
    # ``monkeypatch.undo()`` must not be able to disarm cleanup tracking.
    patcher = pytest.MonkeyPatch()
    patcher.setattr(Database, "__init__", tracked_init)
    patcher.setattr(sqlite3, "connect", tracked_connect)
    yield created

    failures = []
    try:
        for handle in created:
            if getattr(handle, "_conn", None) is None and not isinstance(handle, sqlite3.Connection):
                continue
            try:
                handle.close()
            except Exception as exc:  # noqa: BLE001 - surface, never mask the test failure
                failures.append(f"{type(exc).__name__}: {exc}")
    finally:
        patcher.undo()
    if failures:
        raise RuntimeError(
            "test database cleanup failed for %d instance(s): %s"
            % (len(failures), "; ".join(failures))
        )
