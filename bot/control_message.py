"""Single active bot control message lifecycle for /start and /chat.

Telegram has no atomic "replace message" API. The lifecycle therefore serializes
per chat, deletes the previously recorded control message before sending the
replacement, and only records the replacement after Telegram confirms the send.
A failed delete aborts the replacement (fail closed): keeping the known old
message is safer than creating a second untracked UI message.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TelegramError

from .database_ports import ControlMessageStore

log = logging.getLogger(__name__)

CONTROL_START = "start"
CONTROL_CHAT = "chat"
_CONTROL_COMMANDS = frozenset({CONTROL_START, CONTROL_CHAT})

_NOT_FOUND_MARKERS = (
    "message to delete not found",
    "message not found",
    "message_id_invalid",
    "message identifier is not specified",
    "message can't be found",
)
# Only explicit permission phrases are treated as permission failures. Telegram uses
# "message can't be deleted" for both permission and age/restriction failures, so it
# belongs to the restriction bucket unless a permission phrase is also present.
_PERMISSION_MARKERS = (
    "not enough rights",
    "have no rights",
    "chat_write_forbidden",
    "message delete forbidden",
    "bot is not a member",
    "not a member",
    "not enough rights to delete",
)
_RESTRICTION_MARKERS = (
    "message can't be deleted",
    "can't be deleted",
    "message is too old",
    "too old to delete",
    "can't be deleted for everyone",
)
# A failed content send means no control message was attempted, so the marker
# cannot hide an orphan. Control-send failures are handled separately below.
_SEND_FAILURE_CLEARS_REPLACEMENT = frozenset({"long_content_failed"})


class ControlMessageError(RuntimeError):
    """A failed lifecycle step with a stable, non-secret diagnostic code."""

    def __init__(self, code: str, *, definitive_send_rejection: bool = False) -> None:
        self.code = code
        self.definitive_send_rejection = definitive_send_rejection
        super().__init__(code)


def is_definitive_send_rejection(exc: BaseException) -> bool:
    """Return true only when Telegram proved it rejected the send.

    ``BadRequest`` is a ``NetworkError`` subclass in PTB 22.8, so it must be
    checked before the ambiguous network/retry bucket. ``Forbidden`` is also a
    definitive rejection. Unknown or unclassified exceptions stay ambiguous.
    """
    if isinstance(exc, Forbidden):
        return True
    if isinstance(exc, BadRequest):
        return True
    return False


@dataclass(frozen=True)
class ControlMessageResult:
    message: Any
    previous_message_id: int | None
    deleted_previous: bool
    command: str
    stored: bool = True


def _message_id(message: Any) -> int | None:
    value = getattr(message, "message_id", None)
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def _delete_error_code(exc: BaseException) -> str:
    """Classify a Telegram delete failure using types first, then narrow markers.

    ``BadRequest`` is a ``NetworkError`` subclass in PTB 22.8, so the order below is
    deliberate: type checks that carry meaning must run before the network bucket.
    """
    if isinstance(exc, Forbidden):
        return "delete_forbidden"
    if isinstance(exc, BadRequest):
        text = str(exc).lower()
        if any(marker in text for marker in _NOT_FOUND_MARKERS):
            return "already_gone"
        if any(marker in text for marker in _PERMISSION_MARKERS):
            return "delete_forbidden"
        if any(marker in text for marker in _RESTRICTION_MARKERS):
            return "delete_restricted"
        return "delete_rejected"
    if isinstance(exc, (NetworkError, RetryAfter)):
        return "delete_transient"
    if isinstance(exc, TelegramError):
        return "delete_rejected"
    return "delete_unknown"


@dataclass
class _LockEntry:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    users: int = 0


class ControlMessageLifecycle:
    """Serialize and persist the one active /start or /chat UI message per chat."""

    def __init__(self, db: ControlMessageStore, bot) -> None:
        self.db = db
        self.bot = bot
        self._locks: dict[int, _LockEntry] = {}

    @asynccontextmanager
    async def _chat_lock(self, chat_id: int):
        """Serialize one chat without retaining an unbounded lock per chat.

        ``users`` counts the holder plus every waiter. A lock is removed only after
        its last user leaves and the lock is unlocked, with no await between that
        check and the removal, so a new waiter cannot race the eviction.
        """
        entry = self._locks.get(chat_id)
        if entry is None:
            entry = _LockEntry()
            self._locks[chat_id] = entry
        entry.users += 1
        try:
            async with entry.lock:
                yield
        finally:
            entry.users -= 1
            if entry.users == 0 and not entry.lock.locked():
                self._locks.pop(chat_id, None)

    def _diagnostic(
        self,
        chat_id: int,
        code: str,
        *,
        command: str,
        message_id: int | None = None,
        error_type: str | None = None,
    ) -> None:
        try:
            self.db.record_control_message_diagnostic(
                chat_id,
                code,
                command=command,
                message_id=message_id,
                error_type=error_type,
            )
        except Exception as exc:  # noqa: BLE001 - diagnostics must not hide the primary failure
            log.warning(
                "تعذّر تسجيل تشخيص رسالة التحكم للشات %s (%s)",
                chat_id,
                type(exc).__name__,
            )

    def _clear_replacement(self, chat_id: int, *, command: str) -> None:
        try:
            self.db.clear_control_message_replacement(chat_id)
        except Exception as exc:  # noqa: BLE001 - preserve the primary failure
            self._diagnostic(
                chat_id,
                "replacement_state_clear_failed",
                command=command,
                error_type=type(exc).__name__,
            )

    async def replace(
        self,
        chat_id: int,
        *,
        command: str,
        send: Callable[[], Awaitable[Any]],
        allow_non_control: bool = False,
    ) -> ControlMessageResult:
        if command not in _CONTROL_COMMANDS:
            raise ValueError("unsupported control command")

        async with self._chat_lock(chat_id):
            try:
                pending = self.db.get_control_message_replacement(chat_id)
                previous = self.db.get_active_control_message(chat_id)
            except Exception as exc:
                self._diagnostic(
                    chat_id,
                    "state_read_failed",
                    command=command,
                    error_type=type(exc).__name__,
                )
                raise ControlMessageError("state_read_failed") from exc

            if pending is not None:
                # A previous process stopped after deleting the old message and
                # before recording the replacement. The Telegram message ID is not
                # recoverable through the Bot API, so sending again could create a
                # second untracked control message. Fail closed until an operator
                # confirms the orphan was removed and clears the marker.
                self._diagnostic(
                    chat_id,
                    "uncertain_replacement",
                    command=command,
                    message_id=pending.get("previous_message_id"),
                )
                log.warning(
                    "فيه محاولة استبدال سابقة غير مؤكدة للشات %s — ممنوع إرسال بديل تلقائي",
                    chat_id,
                )
                raise ControlMessageError("uncertain_replacement")

            previous_id = previous["message_id"] if previous else None
            try:
                self.db.begin_control_message_replacement(
                    chat_id, previous_id, command
                )
            except Exception as exc:
                self._diagnostic(
                    chat_id,
                    "replacement_state_write_failed",
                    command=command,
                    message_id=previous_id,
                    error_type=type(exc).__name__,
                )
                raise ControlMessageError("replacement_state_write_failed") from exc

            deleted_previous = False
            if previous is not None:
                try:
                    await self._delete_previous(chat_id, previous, command=command)
                except ControlMessageError:
                    # The send was not attempted; the old state is either intact or
                    # already reconciled. This marker would be a false uncertainty.
                    self._clear_replacement(chat_id, command=command)
                    raise
                deleted_previous = True

            try:
                message = await send()
            except Exception as exc:
                code = (
                    exc.code
                    if isinstance(exc, ControlMessageError) and exc.code
                    else "send_failed"
                )
                self._diagnostic(
                    chat_id,
                    code,
                    command=command,
                    message_id=previous_id,
                    error_type=type(exc).__name__,
                )
                definitive_rejection = bool(
                    getattr(exc, "definitive_send_rejection", False)
                )
                if code in _SEND_FAILURE_CLEARS_REPLACEMENT or definitive_rejection:
                    self._clear_replacement(chat_id, command=command)
                log.warning(
                    "تعذّر إرسال رسالة التحكم (%s) للشات %s — لم تُحفظ رسالة جديدة",
                    type(exc).__name__,
                    chat_id,
                )
                raise

            new_message_id = _message_id(message)
            has_control_markup = getattr(message, "reply_markup", None) is not None
            if allow_non_control and (new_message_id is None or not has_control_markup):
                # A non-control fallback is content, not the control message. There
                # is no control orphan to recover, so the marker is cleared.
                self._diagnostic(
                    chat_id,
                    "non_control_send",
                    command=command,
                    message_id=new_message_id,
                )
                self._clear_replacement(chat_id, command=command)
                return ControlMessageResult(
                    message=message,
                    previous_message_id=previous_id,
                    deleted_previous=deleted_previous,
                    command=command,
                    stored=False,
                )
            if new_message_id is None:
                self._diagnostic(
                    chat_id,
                    "send_no_message_id",
                    command=command,
                    message_id=previous_id,
                )
                log.warning(
                    "رسالة التحكم للشات %s اتبعتت بلا معرّف صالح — لم تُحفظ",
                    chat_id,
                )
                raise ControlMessageError("send_no_message_id")

            try:
                self.db.set_active_control_message(
                    chat_id, new_message_id, command
                )
            except Exception as exc:
                self._diagnostic(
                    chat_id,
                    "persist_failed",
                    command=command,
                    message_id=new_message_id,
                    error_type=type(exc).__name__,
                )
                rolled_back = await self._rollback_new_message(
                    chat_id, new_message_id, command=command
                )
                if rolled_back:
                    self._clear_replacement(chat_id, command=command)
                log.warning(
                    "تعذّر حفظ رسالة التحكم الجديدة للشات %s — لم يُدَّعَ نجاح الاستبدال",
                    chat_id,
                )
                raise ControlMessageError("persist_failed") from exc

            return ControlMessageResult(
                message=message,
                previous_message_id=previous_id,
                deleted_previous=deleted_previous,
                command=command,
            )

    async def _delete_previous(self, chat_id: int, previous: dict, *, command: str) -> None:
        message_id = previous["message_id"]
        try:
            deleted = await self.bot.delete_message(chat_id, message_id)
        except TelegramError as exc:
            code = _delete_error_code(exc)
            if code == "already_gone":
                try:
                    self.db.clear_active_control_message(chat_id)
                except Exception as clear_exc:
                    self._diagnostic(
                        chat_id,
                        "delete_state_clear_failed",
                        command=command,
                        message_id=message_id,
                        error_type=type(clear_exc).__name__,
                    )
                    raise ControlMessageError("delete_state_clear_failed") from clear_exc
                log.info(
                    "رسالة التحكم السابقة للشات %s غير موجودة بالفعل — تمت التسوية",
                    chat_id,
                )
                return
            self._diagnostic(
                chat_id,
                code,
                command=command,
                message_id=message_id,
                error_type=type(exc).__name__,
            )
            log.warning(
                "تعذّر حذف رسالة التحكم السابقة (%s) للشات %s — أُلغي الاستبدال",
                code,
                chat_id,
            )
            raise ControlMessageError(code) from exc
        except Exception as exc:
            self._diagnostic(
                chat_id,
                "delete_unknown",
                command=command,
                message_id=message_id,
                error_type=type(exc).__name__,
            )
            log.warning(
                "فشل حذف رسالة التحكم السابقة (%s) للشات %s — أُلغي الاستبدال",
                type(exc).__name__,
                chat_id,
            )
            raise ControlMessageError("delete_unknown") from exc

        if deleted is False:
            self._diagnostic(
                chat_id,
                "delete_not_confirmed",
                command=command,
                message_id=message_id,
            )
            log.warning(
                "تيليجرام لم يؤكّد حذف رسالة التحكم السابقة للشات %s — أُلغي الاستبدال",
                chat_id,
            )
            raise ControlMessageError("delete_not_confirmed")

        try:
            self.db.clear_active_control_message(chat_id)
        except Exception as exc:
            self._diagnostic(
                chat_id,
                "delete_state_clear_failed",
                command=command,
                message_id=message_id,
                error_type=type(exc).__name__,
            )
            raise ControlMessageError("delete_state_clear_failed") from exc

    async def _rollback_new_message(
        self, chat_id: int, message_id: int, *, command: str
    ) -> bool:
        """Best-effort delete of a just-sent, unpersisted control message.

        Returns ``True`` only when deletion is confirmed or Telegram proves the
        message is already gone. A ``False`` result keeps the pre-send uncertainty
        marker so the next replacement fails closed instead of creating a second
        untracked control message.
        """
        try:
            deleted = await self.bot.delete_message(chat_id, message_id)
        except TelegramError as exc:
            if _delete_error_code(exc) == "already_gone":
                return True
            self._diagnostic(
                chat_id,
                "rollback_delete_failed",
                command=command,
                message_id=message_id,
                error_type=type(exc).__name__,
            )
            return False
        except Exception as exc:  # noqa: BLE001 - rollback is best effort
            self._diagnostic(
                chat_id,
                "rollback_delete_failed",
                command=command,
                message_id=message_id,
                error_type=type(exc).__name__,
            )
            return False
        if deleted is False:
            self._diagnostic(
                chat_id,
                "rollback_delete_failed",
                command=command,
                message_id=message_id,
            )
            return False
        return True
