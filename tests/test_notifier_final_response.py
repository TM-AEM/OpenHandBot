"""Automatic final agent response delivery through the existing notifier.

The final response is fetched at delivery time (not stored in the bounded inbox
message) and is appended only for the authoritative ``finished`` status.
"""
import asyncio
import html
from datetime import datetime, timedelta, timezone

from telegram.error import TelegramError

from bot import handlers as h
from bot.db import Database
from bot.notifier import FINAL_REPLY_MAX_ATTEMPTS, Notifier
from tests import cb_refs
from tests.test_handlers import (
    CONV55,
    CQ,
    ExchangeClient,
    RecBot,
    _t55_cb_update,
    make_context,
)


class FakeBot:
    def __init__(self, fail_times=0):
        self.sent = []
        self.documents = []
        self.fail_times = fail_times

    async def send_message(self, chat_id=None, text=None, parse_mode=None, **kw):
        if self.fail_times:
            self.fail_times -= 1
            raise TelegramError("boom")
        self.sent.append((text, parse_mode))

    async def send_document(self, chat_id=None, document=None, **kw):
        self.documents.append(document)


class FakeClient:
    def __init__(self, items, replies=None, fail_times=0):
        self.items = items
        self.replies = replies or {}
        self.fail_times = fail_times
        self.reply_calls = []
        self.search_calls = 0

    async def search_conversations(self, limit=20, page_id=None):
        self.search_calls += 1
        return {"items": self.items, "next_page_id": None}

    async def get_final_reply(self, conversation_id):
        self.reply_calls.append(conversation_id)
        if self.fail_times:
            self.fail_times -= 1
            raise RuntimeError("reply unavailable")
        return self.replies.get(conversation_id)


def _conv(cid, status):
    return {"id": cid, "title": cid, "execution_status": status}


class _FakeClock:
    """ساعة وهمية قابلة للتقديم — لاختبار بوابات مواعيد الاسترجاع الدائمة حتميًا
    (OHB2-FINAL-REPLY-RECOVERY-RELIABILITY) من غير نوم حقيقي."""

    def __init__(self):
        self._now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self._now

    def advance(self, seconds=3600):
        self._now += timedelta(seconds=seconds)


def _notifier(tmp_path, client, bot, clock=None):
    db = Database(str(tmp_path / "notifier-final.sqlite3"))
    notifier = Notifier(client, db, bot, chat_id=1, base_url="https://app.test", clock=clock)
    db.upsert_notification_state(
        "c1", status="running", notified_status="running", updated_at="t"
    )
    return notifier, db


def _texts(bot):
    return [html.unescape(text) for text, _ in bot.sent]


def test_final_response_is_sent_after_confirmed_completion(tmp_path):
    client = FakeClient([_conv("c1", "finished")], {"c1": "التقرير النهائي"})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())

    assert len(bot.sent) == 1
    assert client.reply_calls == ["c1"]
    assert "التقرير النهائي" in _texts(bot)[0]
    assert "رد الـ agent:" in _texts(bot)[0]
    assert db.get_notification_state("c1").notified_status == "finished"
    db.close()


def test_no_final_response_before_terminal_completion(tmp_path):
    client = FakeClient([_conv("c1", "running")], {"c1": "ليس بعد"})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())

    assert bot.sent == []
    assert client.reply_calls == []
    db.close()


def test_long_final_response_is_complete_and_in_order(tmp_path):
    final = "START\n" + ("ا" * 5000) + "\nEND"
    client = FakeClient([_conv("c1", "finished")], {"c1": final})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())

    assert len(bot.sent) >= 2
    rebuilt = "".join(_texts(bot))
    assert final in rebuilt
    assert rebuilt.index("START") < rebuilt.index("END")
    assert rebuilt.endswith(final)
    db.close()


def test_very_long_final_response_is_complete_in_document_fallback(tmp_path):
    final = "BEGIN\n" + ("ب" * 20000) + "\nTHE-END"
    client = FakeClient([_conv("c1", "finished")], {"c1": final})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())

    assert bot.sent == []
    assert len(bot.documents) == 1
    delivered = bot.documents[0].input_file_content.decode("utf-8")
    assert final in delivered
    assert delivered.index("BEGIN") < delivered.index("THE-END")
    db.close()


def test_repeated_completion_does_not_duplicate_final_response(tmp_path):
    client = FakeClient([_conv("c1", "finished")], {"c1": "مرة واحدة"})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())
    asyncio.run(notifier.tick())

    assert len(bot.sent) == 1
    assert client.reply_calls == ["c1"]
    assert db.list_inbox()[0].delivery_status == "delivered"
    db.close()


def test_send_failure_keeps_event_pending_then_recovers(tmp_path):
    client = FakeClient([_conv("c1", "finished")], {"c1": "بعد إعادة المحاولة"})
    bot = FakeBot(fail_times=1)
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())
    assert bot.sent == []
    assert db.list_inbox()[0].delivery_status == "pending"
    assert db.get_notification_state("c1").notified_status == "running"

    asyncio.run(notifier.tick())
    assert len(bot.sent) == 1
    assert "بعد إعادة المحاولة" in _texts(bot)[0]
    assert db.list_inbox()[0].delivery_status == "delivered"
    db.close()


def test_reply_fetch_failure_does_not_false_confirm(tmp_path):
    client = FakeClient([_conv("c1", "finished")], {"c1": "بعد التعافي"}, fail_times=1)
    bot = FakeBot()
    clock = _FakeClock()
    notifier, db = _notifier(tmp_path, client, bot, clock=clock)

    asyncio.run(notifier.tick())
    assert bot.sent == []
    assert db.list_inbox()[0].delivery_status == "pending"
    assert db.get_notification_state("c1").notified_status == "running"
    # OHB2-FINAL-REPLY-RECOVERY-RELIABILITY: فشل الـ API اتصنّف `api_error` واتأجّل
    # بثبات في محور الاسترجاع (مش غياب مؤكد، ومش نجاح).
    item = db.list_inbox()[0]
    assert item.final_reply_attempts == 1
    assert item.final_reply_last_outcome == "api_error"
    assert item.final_reply_next_retry_at is not None

    # من غير تقديم الساعة: بوابة الميعاد مغلقة ⇒ مفيش جلب تاني (مفيش polling ضيّق).
    asyncio.run(notifier.tick())
    assert client.reply_calls == ["c1"]
    assert bot.sent == []

    clock.advance()
    asyncio.run(notifier.tick())
    assert len(bot.sent) == 1
    assert "بعد التعافي" in _texts(bot)[0]
    assert db.list_inbox()[0].delivery_status == "delivered"
    assert db.get_notification_state("c1").notified_status == "finished"
    db.close()


def test_empty_final_response_is_stated_explicitly(tmp_path):
    client = FakeClient([_conv("c1", "finished")], {"c1": None})
    bot = FakeBot()
    clock = _FakeClock()
    notifier, db = _notifier(tmp_path, client, bot, clock=clock)

    asyncio.run(notifier.tick())

    # OHB2-FINAL-REPLY-RECOVERY-RELIABILITY: الغياب الأول **مش** نجاحًا — الحدث
    # بيتأجّل بثبات (pending + محاولة استرجاع مسجّلة) ومفيش إرسال لحد ما الميزانية
    # تخلص أو الرد يظهر.
    assert bot.sent == []
    item = db.list_inbox()[0]
    assert item.delivery_status == "pending"
    assert item.final_reply_attempts == 1
    assert item.final_reply_last_outcome == "missing"
    assert db.get_notification_state("c1").notified_status == "running"

    for _ in range(FINAL_REPLY_MAX_ATTEMPTS - 1):
        clock.advance()
        asyncio.run(notifier.tick())

    assert len(bot.sent) == 1
    text = _texts(bot)[0]
    assert "رد الـ agent:" not in text
    # الغياب لازم يتقال صريح — مفيش ادّعاء اكتمال كامل برد مفقود.
    assert "مفيش رد نهائي متاح" in text
    assert db.get_notification_state("c1").notified_status == "finished"
    item = db.list_inbox()[0]
    assert item.delivery_status == "delivered"
    assert item.final_reply_attempts == FINAL_REPLY_MAX_ATTEMPTS
    assert item.final_reply_last_outcome == "exhausted"
    assert item.final_reply_next_retry_at is None
    db.close()


def test_non_completion_terminal_does_not_send_final_response(tmp_path):
    client = FakeClient([_conv("c1", "waiting_for_confirmation")], {"c1": "ليس تقريرًا نهائيًا"})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())

    assert len(bot.sent) == 1
    assert "رد الـ agent:" not in _texts(bot)[0]
    assert client.reply_calls == []
    db.close()


def test_final_responses_are_isolated_per_conversation(tmp_path):
    client = FakeClient(
        [_conv("c1", "finished"), _conv("c2", "finished")],
        {"c1": "رد c1", "c2": "رد c2"},
    )
    bot = FakeBot()
    db = Database(str(tmp_path / "notifier-isolation.sqlite3"))
    notifier = Notifier(client, db, bot, chat_id=1, base_url="https://app.test")
    db.upsert_notification_state("c1", status="running", notified_status="running", updated_at="t")
    db.upsert_notification_state("c2", status="running", notified_status="running", updated_at="t")

    asyncio.run(notifier.tick())

    texts = _texts(bot)
    assert len(texts) == 2
    assert any("رد c1" in text and "رد c2" not in text for text in texts)
    assert any("رد c2" in text and "رد c1" not in text for text in texts)
    assert client.reply_calls == ["c1", "c2"]
    db.close()


def test_show_all_callback_remains_available_as_fallback(tmp_path):
    ctx = make_context(1, tmp_path, client=ExchangeClient(CONV55, "برومت", "رد كامل"))
    ctx.bot = RecBot()
    db = ctx.bot_data["db"]
    update = _t55_cb_update(CQ(cb_refs.full_payload(db, "A", 1)))
    update.update_id = 9501

    asyncio.run(h.full_reply(update, ctx))

    assert ctx.bot.messages
    assert "رد كامل" in html.unescape(ctx.bot.messages[0][0])
    db.close()


def test_restart_with_pending_delivery_sends_final_response_once(tmp_path):
    # فشل إرسال ⇒ الحدث يفضل `pending` في القاعدة. إعادة تشغيل = Notifier جديد على نفس
    # القاعدة: لازم يسلّم الرد النهائي مرة واحدة بالظبط (مفيش فقد ولا ازدواج).
    client = FakeClient([_conv("c1", "finished")], {"c1": "رد بعد إعادة التشغيل"})
    bot = FakeBot(fail_times=1)
    notifier, db = _notifier(tmp_path, client, bot)
    asyncio.run(notifier.tick())
    assert db.list_inbox()[0].delivery_status == "pending"

    restarted_client = FakeClient([_conv("c1", "finished")], {"c1": "رد بعد إعادة التشغيل"})
    restarted_bot = FakeBot()
    restarted = Notifier(restarted_client, db, restarted_bot, chat_id=1, base_url="https://app.test")
    asyncio.run(restarted.tick())

    texts = _texts(restarted_bot)
    assert len(texts) == 1
    assert "رد بعد إعادة التشغيل" in texts[0]
    assert db.list_inbox()[0].delivery_status == "delivered"

    # دورة إضافية بعد التسليم ⇒ مفيش إعادة إرسال.
    asyncio.run(restarted.tick())
    assert len(_texts(restarted_bot)) == 1
    db.close()


def test_notifications_disabled_skips_final_response(tmp_path):
    client = FakeClient([_conv("c1", "finished")], {"c1": "مايتقالش"})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)
    db.set_notifications_enabled(False)

    asyncio.run(notifier.tick())

    assert bot.sent == []
    assert client.reply_calls == []  # مفيش جلب رد أصلًا
    assert db.list_inbox() == []
    assert db.get_notification_state("c1").notified_status == "finished"
    db.close()


def test_final_response_html_is_escaped_in_delivery(tmp_path):
    client = FakeClient([_conv("c1", "finished")], {"c1": "<b>bold</b> & <script>x</script>"})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    asyncio.run(notifier.tick())

    raw = bot.sent[0][0]
    assert "&lt;b&gt;" in raw
    assert "<b>" not in raw
    assert "&amp;" in raw
    db.close()


def test_reply_fetch_error_logs_no_secret(tmp_path, caplog):
    from bot import errors

    secret = "super-secret-token-value"
    errors.register_secrets(secret)

    class SecretFailingClient(FakeClient):
        async def get_final_reply(self, conversation_id):
            raise RuntimeError(f"auth failed for {secret}")

    client = SecretFailingClient([_conv("c1", "finished")], {"c1": "x"})
    bot = FakeBot()
    notifier, db = _notifier(tmp_path, client, bot)

    try:
        with caplog.at_level("DEBUG"):
            asyncio.run(notifier.tick())
    finally:
        errors.clear_secrets()

    assert bot.sent == []  # مفيش إرسال ولا ادّعاء نجاح
    assert secret not in caplog.text
    assert db.list_inbox()[0].delivery_status == "pending"
    db.close()


def test_stale_reply_is_not_delivered_as_final(tmp_path):
    # العميل بيرجّع None لأن أحدث رد أقدم من آخر برومت (دور سابق/وسيط).
    client = FakeClient([_conv("c1", "finished")], {"c1": None})
    bot = FakeBot()
    clock = _FakeClock()
    notifier, db = _notifier(tmp_path, client, bot, clock=clock)

    asyncio.run(notifier.tick())

    # المحاولة الأولى: مفيش إرسال أصلًا — الرد القديم ما يتبعتش نهائيًا، والغياب
    # الحالي بيتحوّل لاسترجاع مؤجّل محدود بدل تنبيه فوري.
    assert bot.sent == []

    for _ in range(FINAL_REPLY_MAX_ATTEMPTS - 1):
        clock.advance()
        asyncio.run(notifier.tick())

    assert len(bot.sent) == 1
    text = _texts(bot)[0]
    assert "رد الـ agent:" not in text
    assert "مفيش رد نهائي متاح" in text
    # الاسترجاع اتعمل بالميزانية كاملةً بس — من غير polling لا نهائي.
    assert client.reply_calls == ["c1"] * FINAL_REPLY_MAX_ATTEMPTS
    db.close()
