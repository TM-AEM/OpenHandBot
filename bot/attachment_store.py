"""Narrow attachment-storage boundary used by the reaper.

This module defines :class:`AttachmentStore` — a *structural* (``typing.Protocol``)
contract describing only the attachment-storage operations that
:class:`bot.attachments.AttachmentReaper` consumes. It exists to decouple the
reaper's maintenance/cleanup logic from the concrete :class:`bot.db.Database`
implementation (ISP / DIP) **without** changing any runtime behaviour, transaction
ownership, or public API.

``Database`` already satisfies this protocol structurally — no subclassing, no
adapter, no registration is required, and :data:`bot.app.APP_REAPER` wiring stays
unchanged (``Database`` *is* an ``AttachmentStore``). The protocol is also the
seam that lets tests inject a dependency-free :class:`FakeAttachmentStore`
(``tests/test_attachment_store_r1.py``) to exercise the reaper in isolation.

Scope is deliberately minimal: it contains *only* the nine operations the reaper
actually calls, mirrored verbatim from ``bot.db.Database`` (same names, same
signatures, same sync semantics). Operations outside this surface — dedupe,
audit, outbox, processed-update, intent, cancellation, and the rest of
``Database`` — are intentionally excluded; widening the surface is out of scope
for Phase 1.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .db import AttachmentBatch, AttachmentItem


@runtime_checkable
class AttachmentStore(Protocol):
    """Attachment-storage operations required by ``AttachmentReaper``.

    A structural protocol. Any object implementing these nine methods
    (notably :class:`bot.db.Database`) is accepted by the reaper's constructor,
    which is typed against this protocol.
    """

    def list_all_attachment_items(self) -> list[AttachmentItem]:
        """Return every attachment item row, regardless of status/batch."""
        ...

    def list_all_attachment_batches(self) -> list[AttachmentBatch]:
        """Return every attachment batch row, regardless of status."""
        ...

    def list_attachment_batches_by_status(self, status: str) -> list[AttachmentBatch]:
        """Return attachment batches currently in ``status``."""
        ...

    def list_expired_pending_attachment_batches(self, *, now_iso: str) -> list[AttachmentBatch]:
        """Return pending batches whose TTL deadline has passed as of ``now_iso``.

        Fail-closed: a batch with an invalid or missing deadline is treated as
        expired.
        """
        ...

    def try_transition_attachment_batch_status(
        self,
        batch_id: str,
        *,
        expected_status: str,
        new_status: str,
        now: str,
    ) -> bool:
        """CAS-transition ``batch_id`` from ``expected_status`` to ``new_status``.

        Succeeds (returns ``True``, stamping ``updated_at=now``) only if the
        batch's current status equals ``expected_status``; otherwise returns
        ``False`` (already moved / lost the race). Mirrors ``Database``
        exactly — keyword-only ``expected_status``/``new_status``/``now``, no
        positional status arguments.
        """
        ...

    def get_attachment_batch(self, batch_id: str) -> "AttachmentBatch | None":
        """Return the batch row for ``batch_id``, or ``None`` if it no longer exists."""
        ...

    def list_attachment_items(self, batch_id: str) -> list[AttachmentItem]:
        """Return the attachment items belonging to ``batch_id``."""
        ...

    def list_attachment_items_by_status(self, status: str) -> list[AttachmentItem]:
        """Return attachment items currently in ``status``."""
        ...

    def mark_attachment_item_reaped(self, item_id: str) -> bool:
        """CAS-mark an item ``pending``/``stored`` -> ``reaped``.

        Returns ``True`` on success. Fails (returns ``False``) if the item is
        missing or not in a reapable state (e.g. already reaped).
        """
        ...
