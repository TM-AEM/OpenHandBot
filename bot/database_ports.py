"""Narrow, consumer-oriented Database ports (OHB2-SOLID-R1 Phase 5, ISP-01).

This module declares structural (``typing.Protocol``) contracts for the two
``Database`` consumer surfaces that are both *single-cluster* and *exclusively
consumed* outside ``bot/db.py``. ``Database`` satisfies both ports
structurally — no subclassing, adapter or registration — and the consumers
below are typed against the ports instead of the concrete class. Runtime
behaviour, transaction ownership and wiring are unchanged: every operation
remains a synchronous ``Database`` method on its single connection.

- :class:`ControlMessageStore` — the seven operations
  ``bot.control_message.ControlMessageLifecycle`` calls. No other production
  module calls any of them.
- :class:`ResponseDisplayStore` — the three operations
  ``bot.response_display`` calls. No other production module calls any of
  them.

Signatures are mirrored verbatim from ``bot.db.Database`` and pinned by
``tests/test_database_ports.py`` (signature equality against the concrete
class, plus in-memory doubles driving the real consumers).

Deliberately *not* declared here (see the Phase 5 report for the full
consumer-to-method matrix): ``Notifier`` (28 operations — Phase 4 rejected a
wide protocol for the same surface), the outbox worker helpers (~33
operations spread over many small free functions), ``TelegramPoller``
(11 operations plus ``Database`` class constants), the conversation-refresh
service/worker (15-operation union with long keyword signatures), remote
deletion (9 operations plus class constants and the shared ``is_deleted``),
the handlers' aggregate surface (DIP-01 service-locator territory), and the
composition root in ``bot/app.py``, which legitimately owns the concrete
``Database`` it constructs.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class ControlMessageStore(Protocol):
    """Control-message persistence required by ``ControlMessageLifecycle``."""

    def begin_control_message_replacement(
        self,
        chat_id: int,
        previous_message_id: int | None,
        command: str,
    ) -> None:
        """Persist a pre-send uncertainty marker for a replacement."""
        ...

    def get_control_message_replacement(self, chat_id: int) -> dict | None:
        """Return an unresolved pre-send replacement marker, if valid."""
        ...

    def clear_control_message_replacement(self, chat_id: int) -> None:
        """Drop the replacement uncertainty marker for ``chat_id``."""
        ...

    def get_active_control_message(self, chat_id: int) -> dict | None:
        """Return the stored active control message for ``chat_id``, if valid."""
        ...

    def set_active_control_message(
        self, chat_id: int, message_id: int, command: str
    ) -> None:
        """Record ``message_id`` as the active control message for ``chat_id``."""
        ...

    def clear_active_control_message(self, chat_id: int) -> None:
        """Forget the active control message for ``chat_id``."""
        ...

    def record_control_message_diagnostic(
        self,
        chat_id: int,
        code: str,
        *,
        command: str | None = None,
        message_id: int | None = None,
        error_type: str | None = None,
    ) -> None:
        """Record a stable lifecycle diagnostic code (no message content)."""
        ...


@runtime_checkable
class ResponseDisplayStore(Protocol):
    """Response-display persistence required by ``bot.response_display``."""

    def begin_response_input(
        self, chat_id: int, update_id: int | None, now: str
    ) -> tuple[int, tuple[int, ...]] | None:
        """Start a new response generation. ``None`` ⇒ duplicate/stale update."""
        ...

    def record_response_message(
        self, chat_id: int, generation: int, message_id: int, now: str
    ) -> bool:
        """Record a display part iff ``generation`` is still current."""
        ...

    def note_response_delete_error(self, chat_id: int, note: str, now: str) -> None:
        """Record a failed display deletion (short note, no content)."""
        ...
