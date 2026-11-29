"""Regression guard for OHB2-QW-P8: tests must not leak sqlite3 connections.

The autouse ``_close_test_databases`` fixture in ``tests/conftest.py`` tracks
every ``Database`` and raw ``sqlite3.connect`` handle created during a test and
closes them at teardown. These tests pin the properties the cleanup relies on.
"""

import sqlite3

from bot.db import Database


def test_database_created_in_test_is_tracked_for_teardown(_close_test_databases, tmp_path):
    db = Database(str(tmp_path / "tracked.sqlite3"))

    assert db in _close_test_databases
    assert db.quick_check() is True


def test_raw_sqlite_connection_is_tracked_for_teardown(_close_test_databases, tmp_path):
    conn = sqlite3.connect(str(tmp_path / "raw.sqlite3"))

    assert conn in _close_test_databases


def test_tracked_database_close_is_idempotent(tmp_path):
    db = Database(str(tmp_path / "idempotent.sqlite3"))

    db.close()
    db.close()


def test_tracking_survives_a_test_level_monkeypatch_undo(
    _close_test_databases, monkeypatch, tmp_path
):
    """A test calling ``monkeypatch.undo()`` must not disarm cleanup tracking.

    ``monkeypatch`` is a function-scoped fixture shared with the cleanup fixture,
    so an unqualified ``undo()`` used to revert the cleanup patches too and any
    database created afterwards escaped unclosed (QW-P9).
    """
    probe = Database(str(tmp_path / "probe.sqlite3"))
    monkeypatch.setattr(probe, "quick_check", lambda: False)
    monkeypatch.undo()

    db = Database(str(tmp_path / "after-undo.sqlite3"))

    assert db in _close_test_databases
    assert db.quick_check() is True
