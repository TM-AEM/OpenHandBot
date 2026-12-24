"""Narrow, consumer-oriented boundaries of the attachment subsystem.

This module defines :class:`AttachmentStore` — a *structural* (``typing.Protocol``)
contract describing only the attachment-storage operations that
:class:`bot.attachments.AttachmentReaper` consumes. It exists to decouple the
reaper's maintenance/cleanup logic from the concrete :class:`bot.db.Database`
implementation (ISP / DIP) **without** changing any runtime behaviour, transaction
ownership, or public API.

``Database`` already satisfies this protocol structurally — no subclassing, no
adapter, no registration is required, and the ``AttachmentReaper`` wiring in
``bot/app.py:236`` stays
unchanged (``Database`` *is* an ``AttachmentStore``). The protocol is also the
seam that lets tests inject a dependency-free :class:`FakeAttachmentStore`
(``tests/test_attachment_store_r1.py``) to exercise the reaper in isolation.

Scope is deliberately minimal: it contains *only* the nine operations the reaper
actually calls, mirrored verbatim from ``bot.db.Database`` (same names, same
signatures, same sync semantics). Operations outside this surface — dedupe,
audit, outbox, processed-update, intent, cancellation, and the rest of
``Database`` — are intentionally excluded; widening the surface is out of scope
for Phase 1.

Phase 2 (OHB2-SOLID-R1) extends the same pattern to the two remaining
attachment consumers that still depended on the concrete ``Database`` type:

- :class:`AttachmentStagingStore` — the four operations ``StagingStore``
  actually calls (batch ownership read, item listing, row-first item insert,
  and the conditional ``pending -> stored`` CAS mark).
- :class:`AttachmentIntakeStore` — the operations ``AttachmentService``
  calls directly, plus the two it reaches *transitively* by handing its
  store object to collaborators: ``is_deleted`` (deletion-witness read inside
  the conversation authorizer, fail-closed there) and
  ``latest_pending_attachment_batch`` (batch classification). Both are
  declared here so the service's dependency is explicit and complete —
  nothing reaches for undeclared ``Database`` surface at runtime.

Dependency direction after Phase 2: ``AttachmentService`` / ``StagingStore``
/ ``AttachmentReaper`` depend on these narrow protocols; ``Database``
satisfies all of them structurally in production (wiring unchanged, no
adapter). The protocols *declare* operations only — transaction ownership
stays exactly where it was: every multi-statement operation
(``accept_attachment_item*``, ``cancel_pending_attachment_batch``,
``try_mark_attachment_item_stored``, ``try_transition_*``) remains an atomic
``Database`` transaction on its single connection, and the
outbox/attachment invariant inside ``add_or_group_outbox`` is untouched.

Known remaining limitation (deliberate): ``AttachmentReaper``'s optional
default construction ``StagingStore(db, db_path)`` — used only when no
staging store is injected — additionally requires ``db`` to satisfy
``AttachmentStagingStore``. Production ``Database`` satisfies both protocols,
and tests that exercise the reaper against a sweep-only fake either rely on
the staging DB operations never being reached by the sweep path (the reaper
itself uses only ``store.root`` from its staging collaborator) or inject a
store explicitly. Splitting the concrete ``Database`` god-class itself, and
the outbox transaction boundary, remain out of scope: moving them would
relocate transaction ownership for no behavioral gain.

Phase 3 (OHB2-SOLID-R1) declares the boundary of the last attachment
consumer, outbox delivery (``bot.outbox._upload_attachment_batch``):

- :class:`AttachmentDeliveryStore` — two reads (batch, items). Delivery never
  writes attachment state: it records the outcome on the *outbox* row, and the
  ``trg_outbox_attachment_update`` SQLite trigger mirrors it into the batch
  inside that same statement.
- :class:`StagedAttachmentReader` — one bounded byte read, satisfied by
  ``StagingStore``.

Acceptance (``batch -> dispatching`` plus the outbox row) intentionally has no
protocol of its own: it is one ``BEGIN IMMEDIATE`` transaction owned by
``Database.add_or_group_outbox``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

from .db import ATTACHMENT_BATCH_PENDING, AttachmentBatch, AttachmentItem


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


@runtime_checkable
class AttachmentStagingStore(Protocol):
    """Attachment-storage operations required by ``StagingStore``.

    Phase 2 surface: exactly the four ``Database`` operations the staging
    row-first flow calls — ownership-checked batch read, item listing,
    item insert, and the conditional stored-mark. Signatures mirror
    ``Database`` verbatim (including the optional ``telegram_id`` ownership
    filter, which staging passes explicitly; there is no narrowing here).
    Transaction ownership is unchanged: ``try_mark_attachment_item_stored``
    remains the atomic ``Database`` CAS (item ``pending`` + parent batch
    ``pending`` + batch deadline, fail-closed).
    """

    def get_attachment_batch(
        self, batch_id: str, *, telegram_id: int | None = None
    ) -> AttachmentBatch | None:
        """Return the batch row for ``batch_id`` (ownership-filtered if given)."""
        ...

    def list_attachment_items(self, batch_id: str) -> list[AttachmentItem]:
        """Return the attachment items belonging to ``batch_id``."""
        ...

    def add_attachment_item(
        self,
        item_id: str,
        batch_id: str,
        staging_token: str | None = None,
        display_name: str | None = None,
        size_bytes: int | None = None,
        content_sha256: str | None = None,
        status: str = ATTACHMENT_BATCH_PENDING,
        now: str | None = None,
    ) -> None:
        """Insert one attachment item row (row-first; before any bytes)."""
        ...

    def try_mark_attachment_item_stored(
        self,
        item_id: str,
        *,
        size_bytes: int,
        staging_token: str | None = None,
        content_sha256: str | None = None,
        now: str | None = None,
    ) -> bool:
        """Atomically mark a ``pending`` item ``stored`` (CAS).

        ``Database`` applies this inside one ``BEGIN IMMEDIATE`` transaction
        conditioned on the item still being ``pending``, the parent batch
        still existing and ``pending``, and ``now`` being before the batch
        deadline (fail-closed on unparseable timestamps). Returns ``True``
        only when exactly one row was updated.
        """
        ...


@runtime_checkable
class AttachmentIntakeStore(Protocol):
    """Attachment-storage operations required by ``AttachmentService``.

    Phase 2 surface: the six operations the service calls directly
    (``awaiting_state``, batch transition/read, the two atomic accept
    writes, pending-batch cancel) plus the two reached transitively because
    the service hands its store object to collaborators — ``is_deleted``
    (deletion-witness check in the conversation authorizer; that layer is
    fail-closed on any read error) and ``latest_pending_attachment_batch``
    (batch classification). Signatures mirror ``Database`` verbatim.

    The accept/cancel operations keep their existing transaction ownership
    inside ``Database`` (each is a single atomic unit there, including the
    processed-update duplicate guard); this protocol only declares them.
    """

    def awaiting_state(
        self, telegram_id: int
    ) -> tuple[str | None, str | None, str | None, datetime | None]:
        """Return the owner's awaiting-selection state (kind/title/time)."""
        ...

    def is_deleted(self, conversation_id: str) -> bool:
        """Return ``True`` if a live deletion witness exists for the chat."""
        ...

    def latest_pending_attachment_batch(
        self, telegram_id: int, conversation_id: str
    ) -> AttachmentBatch | None:
        """Return the newest ``pending`` batch for owner+conversation, if any."""
        ...

    def get_attachment_batch(
        self, batch_id: str, *, telegram_id: int | None = None
    ) -> AttachmentBatch | None:
        """Return the batch row for ``batch_id`` (ownership-filtered if given)."""
        ...

    def try_transition_attachment_batch_status(
        self,
        batch_id: str,
        *,
        expected_status: str,
        new_status: str,
        now: str,
    ) -> bool:
        """CAS-transition ``batch_id`` from ``expected_status`` to ``new_status``."""
        ...

    def accept_attachment_item(
        self,
        batch: AttachmentBatch,
        *,
        item_id: str,
        display_name: str | None,
        now: str,
        update_id: int | None = None,
        staging_token: str | None = None,
    ) -> str | None:
        """Append an item to ``batch`` atomically; ``None`` on duplicate update."""
        ...

    def accept_attachment_item_into_new_batch(
        self,
        *,
        telegram_id: int,
        conversation_id: str,
        batch_id: str,
        item_id: str,
        t0: str,
        display_name: str | None,
        now: str,
        update_id: int | None = None,
        staging_token: str | None = None,
    ) -> str | None:
        """Create a new batch (``t0`` fixed) + first item atomically."""
        ...

    def cancel_pending_attachment_batch(
        self, telegram_id: int, batch_id: str, *, now: str, update_id: int | None = None
    ) -> str:
        """CAS-cancel one ``pending`` batch of ``telegram_id``; return its status."""
        ...


@runtime_checkable
class AttachmentDeliveryStore(Protocol):
    """Attachment reads required by outbox delivery (read-only by design)."""

    def get_attachment_batch(
        self, batch_id: str, *, telegram_id: int | None = None
    ) -> AttachmentBatch | None:
        """Return the batch row for ``batch_id`` (ownership-filtered if given)."""
        ...

    def list_attachment_items(self, batch_id: str) -> list[AttachmentItem]:
        """Return the batch items in stable order (defines the upload order)."""
        ...


@runtime_checkable
class StagedAttachmentReader(Protocol):
    """Verified read of one staged file, satisfied by ``StagingStore``."""

    def read(
        self,
        token: str,
        expected_size: int,
        *,
        expected_sha256: str | None = None,
    ) -> bytes:
        """Return the bytes, raising on any token, size or digest mismatch."""
        ...
