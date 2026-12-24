"""OHB2-FINAL-REPLY-RECOVERY-RELIABILITY: استرجاع الرد النهائي المؤجّل بثبات.

العيب الأصلي: عند `finished` كان المُبلّغ بيجلب الرد مرة واحدة؛ لو لسه مش ظاهر
في OpenHands (None) كان بيبعت تنبيه الغياب ويعلّم الحدث `delivered` وحالة الإشعار
`finished` — فالرد الحقيقي (لو ظهر بعد كده) كان بيفقد للأبد رغم إن التسليم كان
«ناجحًا» شكليًا.

العقد الجديد:
- اكتمال OpenHands ≠ تسليم الرد. الغياب القابل للاسترجاع أو فشل API مؤقت ⇒ الحدث
  يفضل `pending` بموعد استرجاع دائم (تراجع أسّي محدود) في أعمدة `final_reply_*`
  على صف الصندوق — بيصمد قدام restart، ومحاولاته مستقلة عن محاولات تليجرام.
- استنفاد ميزانية الاسترجاع ⇒ تنبيه الغياب الصريح مرة واحدة وحالة طرفية دائمة
  (`exhausted`) — مفيش إعادة جدولة بعد التسليم أبدًا.
- تصنيف العميل (missing/ambiguous) وفشل الـ API (api_error) تلات نتائج مميزة
  مسجّلة في `final_reply_last_outcome` — مفيش خلط بينها وبين غياب مؤكد.

كل الاختبارات حتمية: عملاء وهميون بساعات وهمية، وبتفحص الحالة المخزّنة والسلوك
الملحوظ معًا. مفيش أي نداء حي.
"""
import asyncio
import html
import sqlite3
from datetime import datetime, timedelta, timezone

from telegram.error import TelegramError

from bot.db import Database, INBOX_DELIVERY_PENDING
from bot.errors import ApiError
from bot.notifier import FINAL_REPLY_BACKOFF_BASE_SECONDS, FINAL_REPLY_MAX_ATTEMPTS, Notifier
from bot.openhands_client import FINAL_REPLY_AMBIGUOUS, FINAL_REPLY_MISSING
from tests.test_openhands_client import _exchange_client, _finish, _msg


class _FakeClock:
    def __init__(self):
        self._now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self._now

    def advance(self, seconds=3600):
        self._now += timedelta(seconds=seconds)

    def iso_after(self, seconds):
        return (self._now + timedelta(seconds=seconds)).isoformat()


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


class _QueueClient:
    """عميل بنتائج مُعدّة لكل محادثة: كل عنصر إما قيمة جاهزة أو استثناء يُرفع.
    آخر عنصر بيتبعت لو المحادثة اتنادت تاني (محاكاة «دايمًا غائب»)."""

    def __init__(self, items, outcomes):
        self.items = items
        self._outcomes = {cid: list(seq) for cid, seq in outcomes.items()}
        self.calls = []

    async def search_conversations(self, limit=20, page_id=None):
        return {"items": self.items, "next_page_id": None}

    def _next(self, cid):
        self.calls.append(cid)
        seq = self._outcomes.get(cid) or [None]
        item = seq[0] if len(seq) == 1 else seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class ClassifiedClient(_QueueClient):
    async def get_final_reply_classified(self, conversation_id):
        return self._next(conversation_id)


class LegacyClient(_QueueClient):
    async def get_final_reply(self, conversation_id):
        return self._next(conversation_id)


class NoGetterClient:
    """عميل قديم بلا أي جالب رد نهائي (العقد القديم: تنبيه غياب فوري)."""

    def __init__(self, items):
        self.items = items

    async def search_conversations(self, limit=20, page_id=None):
        return {"items": self.items, "next_page_id": None}


def _conv(cid, status="finished"):
    return {"id": cid, "title": cid, "execution_status": status}


def _make(tmp_path, client, bot, clock, name="recovery.sqlite3"):
    path = str(tmp_path / name)
    db = Database(path)
    notifier = Notifier(
        client, db, bot, chat_id=1, base_url="https://app.test", clock=clock
    )
    return notifier, db, path


def _seed(db, cid):
    db.upsert_notification_state(
        cid, status="running", notified_status="running", updated_at="t"
    )


def _texts(bot):
    return [html.unescape(text) for text, _ in bot.sent]


def _item(db, cid):
    items = [it for it in db.list_inbox() if it.conversation_id == cid]
    assert items, f"مفيش حدث صندوق للمحادثة {cid}"
    return items[0]


def _tick(notifier):
    asyncio.run(notifier.tick())


def _drive_to_send(notifier, clock, bot, max_ticks=FINAL_REPLY_MAX_ATTEMPTS + 2):
    """يقدّم الساعة دورةً دورة لحد ما حاجة تتبعت (أو سقف الدورات يخلص)."""
    for _ in range(max_ticks):
        if bot.sent or bot.documents:
            return
        clock.advance()
        _tick(notifier)


# --------------------------------------------------------------------- أساسي


def test_first_attempt_success_records_found_state(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [("التقرير النهائي", None)]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)

    assert len(bot.sent) == 1
    assert "التقرير النهائي" in _texts(bot)[0]
    assert client.calls == ["c1"]
    item = _item(db, "c1")
    assert item.delivery_status == "delivered"
    assert item.final_reply_attempts == 1
    assert item.final_reply_last_outcome == "found"
    assert item.final_reply_next_retry_at is None
    # F-01: الرد اتثبّت في الصف نفسه (مش بس نتيجة) ليعاد استخدامه بلا جلب.
    assert item.final_reply_text == "التقرير النهائي"
    assert db.get_notification_state("c1").notified_status == "finished"
    db.close()


def test_reply_appears_after_several_cycles(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient(
        [_conv("c1")],
        {"c1": [(None, "missing"), (None, "missing"), ("رد متأخر", None)]},
    )
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert bot.sent == []
    item = _item(db, "c1")
    assert item.delivery_status == "pending"
    assert item.final_reply_attempts == 1
    assert item.final_reply_last_outcome == "missing"
    assert item.final_reply_next_retry_at is not None
    assert db.get_notification_state("c1").notified_status == "running"

    # بوابة الميعاد: دورة فورية تانية ما بتجلبش (مفيش polling ضيّق).
    _tick(notifier)
    assert client.calls == ["c1"]
    assert bot.sent == []

    clock.advance()
    _tick(notifier)
    assert bot.sent == []
    assert client.calls == ["c1", "c1"]
    assert _item(db, "c1").final_reply_attempts == 2

    clock.advance()
    _tick(notifier)
    assert len(bot.sent) == 1
    assert "رد متأخر" in _texts(bot)[0]
    assert client.calls == ["c1", "c1", "c1"]
    item = _item(db, "c1")
    assert item.delivery_status == "delivered"
    assert item.final_reply_attempts == 3
    assert item.final_reply_last_outcome == "found"
    assert db.get_notification_state("c1").notified_status == "finished"
    db.close()


def test_backoff_gates_polling_until_due(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [(None, "missing")]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert client.calls == ["c1"]
    item = _item(db, "c1")
    assert item.final_reply_attempts == 1

    # أقل من التأخير الأساسي (30ث): البوابة مقفولة.
    clock.advance(int(FINAL_REPLY_BACKOFF_BASE_SECONDS) - 5)
    _tick(notifier)
    assert client.calls == ["c1"]

    # عدّينا أول تأخير: المحاولة التانية بتحصل، والتأخير بيكبر (60ث).
    clock.advance(10)
    _tick(notifier)
    assert client.calls == ["c1", "c1"]
    assert _item(db, "c1").final_reply_attempts == 2

    clock.advance(45)
    _tick(notifier)
    assert client.calls == ["c1", "c1"]  # لسه قبل 60ث

    clock.advance(20)
    _tick(notifier)
    assert client.calls == ["c1", "c1", "c1"]
    db.close()


def test_transient_api_failure_is_recoverable(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient(
        [_conv("c1")],
        {"c1": [ApiError("down"), ApiError("down"), ("بعد التعافي", None)]},
    )
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert bot.sent == []
    item = _item(db, "c1")
    assert item.delivery_status == "pending"
    assert item.final_reply_last_outcome == "api_error"
    assert item.final_reply_attempts == 1
    # فشل الـ API ما بيستهلكش ميزانية التسليم لتليجرام.
    assert item.delivery_attempts == 0

    clock.advance()
    _tick(notifier)
    assert bot.sent == []
    assert _item(db, "c1").final_reply_last_outcome == "api_error"

    clock.advance()
    _tick(notifier)
    assert len(bot.sent) == 1
    assert "بعد التعافي" in _texts(bot)[0]
    item = _item(db, "c1")
    assert item.delivery_status == "delivered"
    assert item.final_reply_last_outcome == "found"
    db.close()


def test_confirmed_absence_exhausts_budget_then_notifies_once(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [(None, "missing")]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _drive_to_send(notifier, clock, bot)

    assert len(bot.sent) == 1
    text = _texts(bot)[0]
    assert "رد الـ agent:" not in text
    assert "مفيش رد نهائي متاح" in text
    item = _item(db, "c1")
    assert item.delivery_status == "delivered"
    assert item.final_reply_attempts == FINAL_REPLY_MAX_ATTEMPTS
    assert item.final_reply_last_outcome == "exhausted"
    assert item.final_reply_next_retry_at is None
    assert db.get_notification_state("c1").notified_status == "finished"
    assert client.calls == ["c1"] * FINAL_REPLY_MAX_ATTEMPTS

    # الحالة الطرفية دائمة: دورات لاحقة ما بتعيدش الجلب ولا الإرسال أبدًا.
    clock.advance(86400)
    _tick(notifier)
    clock.advance(86400)
    _tick(notifier)
    assert len(bot.sent) == 1
    assert client.calls == ["c1"] * FINAL_REPLY_MAX_ATTEMPTS
    db.close()


def test_ambiguous_identity_fails_closed(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [(None, "ambiguous")]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert bot.sent == []
    item = _item(db, "c1")
    assert item.final_reply_last_outcome == "ambiguous"
    assert db.get_notification_state("c1").notified_status == "running"

    _drive_to_send(notifier, clock, bot)
    assert len(bot.sent) == 1
    text = _texts(bot)[0]
    # هوية غامضة ⇒ الرد ما بيتبعتش أبدًا؛ التنبيه الصريح بس.
    assert "رد الـ agent:" not in text
    assert "مفيش رد نهائي متاح" in text
    assert _item(db, "c1").final_reply_last_outcome == "exhausted"
    db.close()


# ------------------------------------------------------- هوية المحادثة/الحداثة


def test_foreign_conversation_reply_never_crosses(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient(
        [_conv("c1"), _conv("c2")],
        {
            "c1": [(None, "missing"), ("رد c1 الخاص", None)],
            "c2": [("رد c2 الخاص", None)],
        },
    )
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")
    _seed(db, "c2")

    _tick(notifier)
    # c1 مؤجّلة، c2 اتسلّمت — ورد c2 ما دخلش إشعار c1 بأي شكل.
    assert len(bot.sent) == 1
    assert "رد c2 الخاص" in _texts(bot)[0]
    assert "رد c1 الخاص" not in _texts(bot)[0]
    assert _item(db, "c1").delivery_status == "pending"
    assert _item(db, "c2").delivery_status == "delivered"
    assert client.calls == ["c1", "c2"]

    clock.advance()
    _tick(notifier)
    assert len(bot.sent) == 2
    assert "رد c1 الخاص" in _texts(bot)[1]
    assert "رد c2 الخاص" not in _texts(bot)[1]
    assert client.calls == ["c1", "c2", "c1"]
    db.close()


# ------------------------------------------------------------ restart/stale


def test_restart_resumes_pending_retrieval(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient(
        [_conv("c1")], {"c1": [(None, "missing"), ("رد بعد إعادة التشغيل", None)]}
    )
    bot = FakeBot()
    notifier, db, path = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert bot.sent == []
    assert _item(db, "c1").final_reply_attempts == 1
    db.close()

    # إعادة تشغيل كاملة: قاعدة جديدة على نفس الملف + مُبلّغ جديد.
    db2 = Database(path)
    notifier2 = Notifier(
        client, db2, bot, chat_id=1, base_url="https://app.test", clock=clock
    )
    clock.advance()
    _tick(notifier2)

    assert len(bot.sent) == 1
    assert "رد بعد إعادة التشغيل" in _texts(bot)[0]
    item = _item(db2, "c1")
    assert item.final_reply_attempts == 2  # العدّاد صمد قدام restart
    assert item.delivery_status == "delivered"
    db2.close()


def test_delivered_reply_is_never_rescheduled(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [("مرة واحدة", None)]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    _tick(notifier)
    clock.advance(86400)
    _tick(notifier)

    assert len(bot.sent) == 1
    assert client.calls == ["c1"]
    assert _item(db, "c1").delivery_status == "delivered"
    db.close()


# ------------------------------------------- فصل الاسترجاع عن التسليم/النافذة


def test_telegram_failure_keeps_retrieval_and_delivery_separate(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [("الرد الجاهز", None)]})
    bot = FakeBot(fail_times=1)
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert bot.sent == []
    item = _item(db, "c1")
    # الرد اتسترجع فعلًا (found) واتثبّت، لكن التسليم لتليجرام فشل — المحوران منفصلان:
    assert item.delivery_status == "pending"
    assert item.final_reply_last_outcome == "found"
    assert item.final_reply_attempts == 1
    assert item.delivery_attempts == 1
    assert item.final_reply_next_retry_at is None  # مفيش تأجيل استرجاع
    assert item.final_reply_text == "الرد الجاهز"  # F-01: مُثبَّت في الصف
    assert db.get_notification_state("c1").notified_status == "running"

    clock.advance()
    _tick(notifier)
    assert len(bot.sent) == 1
    assert "الرد الجاهز" in _texts(bot)[0]
    # F-01: إعادة التسليم استخدمت المُثبَّت — صفر جلب إضافي وصفر استهلاك ميزانية.
    assert client.calls == ["c1"]
    item = _item(db, "c1")
    assert item.delivery_status == "delivered"
    assert item.delivery_attempts == 1  # نجاح التسليم ما زوّدش عدّاد الفشل
    assert item.final_reply_attempts == 1  # ← كان 2 قبل إصلاح F-01 (جلب مكرر)
    assert item.final_reply_last_outcome == "found"
    db.close()


def test_crash_window_after_telegram_accept_is_at_least_once(tmp_path, monkeypatch):
    """نافذة crash الموثّقة في docstring المُبلّغ (مفيش exactly-once): تليجرام
    بيقبل الرسالة وبعدها كتابة علامة التسليم المعلّق بتفشل ⇒ بعد إعادة المحاولة
    الرسالة بتتبعت تاني (ازدواج محتمل واحد)، وبعدين الحالة بتستقر متسقة."""
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [("رد النافذة", None)]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    original = db.set_notifier_pending
    state = {"fail": True}

    def flaky(*args, **kwargs):
        if state["fail"]:
            state["fail"] = False
            raise RuntimeError("crash mid-write")
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "set_notifier_pending", flaky)

    _tick(notifier)
    # تليجرام قبل الإرسال، لكن التسجيل الدائم ما حصلش: لسه pending وغير مُبلّغ.
    assert len(bot.sent) == 1
    assert db.get_notification_state("c1").notified_status == "running"
    assert _item(db, "c1").delivery_status == "pending"

    _tick(notifier)
    # إعادة الإرسال في نافذة crash موثّقة — وبعدها اتساق كامل.
    assert len(bot.sent) == 2
    assert _item(db, "c1").delivery_status == "delivered"
    assert db.get_notification_state("c1").notified_status == "finished"
    db.close()


def test_legacy_getter_client_defers_then_delivers(tmp_path):
    clock = _FakeClock()
    client = LegacyClient([_conv("c1")], {"c1": [None, "رد العميل القديم"]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert bot.sent == []
    item = _item(db, "c1")
    assert item.final_reply_last_outcome == "missing"
    assert item.final_reply_attempts == 1

    clock.advance()
    _tick(notifier)
    assert len(bot.sent) == 1
    assert "رد العميل القديم" in _texts(bot)[0]
    db.close()


def test_client_without_any_getter_keeps_immediate_notice(tmp_path):
    """عميل بلا وسيلة استرجاع أصلًا: العقد القديم محفوظ (تنبيه فوري) — التأجيل
    بلا آلية جلب ما لهوش معنى، والعميل الحقيقي بيدعم التصنيف دايمًا."""
    clock = _FakeClock()
    client = NoGetterClient([_conv("c1")])
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)

    assert len(bot.sent) == 1
    assert "مفيش رد نهائي متاح" in _texts(bot)[0]
    item = _item(db, "c1")
    assert item.delivery_status == "delivered"
    assert item.final_reply_attempts == 0
    assert item.final_reply_last_outcome is None
    db.close()


# ---------------------------------------------------------- مسار الاسترجاع


def _seed_pending_finished(db, clock, cid="c9"):
    db.upsert_notification_state(
        cid, status="running", notified_status="running", updated_at="t"
    )
    seq = db.note_transition(cid, "finished", terminal=True, now=clock().isoformat())
    eid = db.add_inbox_event(
        cid, "t", "proactive", "pmsg", clock().isoformat(),
        event_key=f"{cid}|proactive|{seq}", chat_id=1,
        transition_status="finished", transition_seq=seq,
    )
    assert eid is not None
    return eid


def test_recovery_path_resumes_deferred_finished_event(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([], {"c9": [("رد الاسترجاع", None)]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    eid = _seed_pending_finished(db, clock)
    # محاولة استرجاع سابقة فات ميعادها ⇒ الحدث مستحق للاسترجاع.
    db.record_final_reply_attempt(
        eid, outcome="missing",
        next_retry_at=(clock() - timedelta(hours=1)).isoformat(),
    )

    _tick(notifier)  # المحادثة مش في البحث ⇒ مسار `_recover_pending_events` بس

    assert len(bot.sent) == 1
    assert "رد الاسترجاع" in _texts(bot)[0]
    assert client.calls == ["c9"]
    item = db.get_inbox_item(eid)
    assert item.delivery_status == "delivered"
    assert item.final_reply_attempts == 2  # missing قديمة + found
    assert item.final_reply_last_outcome == "found"
    assert db.get_notification_state("c9").notified_status == "finished"
    db.close()


def test_recovery_path_respects_future_retrieval_deadline(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([], {"c9": [("رد لاحق", None)]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    eid = _seed_pending_finished(db, clock)
    db.record_final_reply_attempt(
        eid, outcome="missing", next_retry_at=clock.iso_after(3600)
    )

    _tick(notifier)
    # الميعاد لسه ما جاش: لا جلب ولا إرسال، والحدث لسه pending بمحاولة واحدة.
    assert bot.sent == []
    assert client.calls == []
    item = db.get_inbox_item(eid)
    assert item.delivery_status == INBOX_DELIVERY_PENDING
    assert item.final_reply_attempts == 1
    assert item.claim_token is None

    clock.advance(7200)
    _tick(notifier)
    assert len(bot.sent) == 1
    assert "رد لاحق" in _texts(bot)[0]
    assert db.get_inbox_item(eid).delivery_status == "delivered"
    db.close()


# ------------------------------------------- تصنيف العميل الحقيقي (وحدة)


def test_client_classified_found_matches_legacy_getter():
    client = _exchange_client(
        [_msg("user", "البرومت", "2026-01-01T00:00:00Z"),
         _msg("agent", "الرد النهائي", "2026-01-01T00:01:00Z")],
        [_finish("تقرير الإنهاء", "2026-01-01T00:02:00Z")],
    )
    text, reason = asyncio.run(client.get_final_reply_classified("c"))
    assert (text, reason) == ("تقرير الإنهاء", None)
    # توافق كامل مع الجالب القديم في حالة الوجود.
    assert asyncio.run(client.get_final_reply("c")) == text


def test_client_classified_stale_reply_is_missing():
    # رد دور سابق أقدم من آخر برومت ⇒ مش مؤهّل دلوقتي (missing، مش ambiguous).
    client = _exchange_client(
        [_msg("agent", "رد الدور القديم", "2026-01-01T00:01:00Z"),
         _msg("user", "برومت جديد", "2026-01-01T00:02:00Z")],
        [],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_MISSING,
    )
    assert asyncio.run(client.get_final_reply("c")) is None


def test_client_classified_candidate_without_timestamp_is_ambiguous():
    client = _exchange_client(
        [_msg("user", "البرومت", "2026-01-01T00:00:00Z"),
         _msg("agent", "رد بلا وقت")],
        [],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_AMBIGUOUS,
    )


def test_client_classified_candidate_without_user_window_is_ambiguous():
    # مرشّح بطابع سليم بس مفيش برومت قابل للتحليل في النافذة ⇒ حداثة مش قابلة للإثبات.
    client = _exchange_client(
        [_msg("agent", "رد", "2026-01-01T00:01:00Z")], [],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_AMBIGUOUS,
    )


def test_client_classified_unparseable_user_is_ambiguous():
    client = _exchange_client(
        [_msg("user", "برومت بلا وقت"),
         _msg("agent", "رد", "2026-01-01T00:01:00Z")],
        [],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_AMBIGUOUS,
    )


def test_client_classified_no_candidate_is_missing():
    client = _exchange_client(
        [_msg("user", "البرومت", "2026-01-01T00:00:00Z")], [],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_MISSING,
    )


# ---------------------------------------------------------------- الهجرة


_OLD_INBOX_DDL = """
CREATE TABLE notification_inbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    read_at TEXT,
    event_key TEXT,
    delivery_status TEXT NOT NULL DEFAULT 'delivered',
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TEXT,
    delivered_at TEXT,
    last_error TEXT,
    next_retry_at TEXT,
    chat_id INTEGER,
    transition_status TEXT,
    transition_seq INTEGER,
    claim_token TEXT,
    claim_at TEXT,
    archived_at TEXT
);
"""


def test_migration_adds_retrieval_columns_to_existing_db(tmp_path):
    path = str(tmp_path / "old.sqlite3")
    conn = sqlite3.connect(path)
    conn.execute(_OLD_INBOX_DDL)
    cur = conn.execute(
        "INSERT INTO notification_inbox "
        "(conversation_id, title, kind, message, created_at, event_key, "
        " delivery_status, chat_id, transition_status, transition_seq) "
        "VALUES('c1', 't', 'proactive', 'm', 't', 'k1', 'pending', 1, "
        "'finished', 1)"
    )
    eid = cur.lastrowid
    conn.commit()
    conn.close()

    db = Database(path)  # بيفتح القاعدة القديمة وبيطبّق الهجرات الإضافية

    raw = sqlite3.connect(path)
    cols = {row[1] for row in raw.execute("PRAGMA table_info(notification_inbox)")}
    raw.close()
    assert {"final_reply_attempts", "final_reply_next_retry_at",
            "final_reply_last_outcome", "final_reply_text"} <= cols

    item = db.get_inbox_item(eid)
    assert item is not None
    # الصف القديم سليم: التسليم كما هو، ومحور الاسترجاع فاضي (أول محاولة لاحقًا).
    assert item.delivery_status == "pending"
    assert item.final_reply_attempts == 0
    assert item.final_reply_next_retry_at is None
    assert item.final_reply_last_outcome is None
    assert item.final_reply_text is None
    db.close()

    # إعادة فتح القاعدة المهاجَرة: التهيئة التانية idempotent (نفس الأعمدة بالضبط،
    # والصف ما اتمسش) — آمن على القواعد المهاجَرة جزئيًا والمهاجَرة كاملة.
    db2 = Database(path)
    raw2 = sqlite3.connect(path)
    cols2 = {row[1] for row in raw2.execute("PRAGMA table_info(notification_inbox)")}
    raw2.close()
    assert cols2 == cols
    item2 = db2.get_inbox_item(eid)
    assert item2.delivery_status == "pending"
    assert item2.final_reply_attempts == 0
    assert item2.final_reply_text is None
    db2.close()


# ------------------------------------- F-01: الرد المُثبَّت عبر محاولات التسليم


def _bare_event(db, cid="c1"):
    return db.add_inbox_event(
        cid, "t", "proactive", "m", "t", event_key=f"{cid}-k", chat_id=1,
        transition_status="finished", transition_seq=1,
    )


def test_found_reply_persisted_and_reused_without_refetch(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [("نص مُثبَّت", None)]})
    bot = FakeBot(fail_times=2)
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)  # found + persisted، تليجرام يفشل
    item = _item(db, "c1")
    assert item.final_reply_text == "نص مُثبَّت"
    assert item.final_reply_attempts == 1
    assert client.calls == ["c1"]

    clock.advance()
    _tick(notifier)  # تليجرام يفشل تاني — صفر جلب وصفر استهلاك ميزانية استرجاع
    assert client.calls == ["c1"]
    item = _item(db, "c1")
    assert item.final_reply_attempts == 1
    assert item.delivery_attempts == 2
    assert item.final_reply_last_outcome == "found"
    assert item.final_reply_text == "نص مُثبَّت"

    clock.advance()
    _tick(notifier)  # النجاح التالت من المُثبَّت وحده
    assert len(bot.sent) == 1
    assert "نص مُثبَّت" in _texts(bot)[0]
    assert client.calls == ["c1"]
    assert _item(db, "c1").final_reply_attempts == 1
    db.close()


def test_persisted_reply_survives_api_outage(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [("النص الثابت", None)]})
    bot = FakeBot(fail_times=1)
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert _item(db, "c1").final_reply_text == "النص الثابت"

    # الـ API يقع تمامًا بعد التثبيت — التسليم بيكمل من المُثبَّت من غير أي جلب.
    client._outcomes["c1"] = [ApiError("down")]
    clock.advance()
    _tick(notifier)
    assert len(bot.sent) == 1
    assert "النص الثابت" in _texts(bot)[0]
    assert client.calls == ["c1"]  # جلب واحد بس في العمر كله
    db.close()


def test_persisted_reply_survives_restart(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([_conv("c1")], {"c1": [("رد ناجٍ", None)]})
    bot = FakeBot(fail_times=1)
    notifier, db, path = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    _tick(notifier)
    assert _item(db, "c1").final_reply_text == "رد ناجٍ"
    db.close()

    db2 = Database(path)
    notifier2 = Notifier(
        client, db2, bot, chat_id=1, base_url="https://app.test", clock=clock
    )
    clock.advance()
    _tick(notifier2)
    assert len(bot.sent) == 1
    assert "رد ناجٍ" in _texts(bot)[0]
    assert client.calls == ["c1"]  # إعادة التشغيل ما جلبتش تاني
    db2.close()


def test_persisted_reply_cannot_be_overwritten(tmp_path):
    db = Database(str(tmp_path / "ow.sqlite3"))
    eid = _bare_event(db)

    assert db.persist_final_reply_text(eid, "الأصلي") is True
    # أول تثبيت يفوز: أي كتابة لاحقة (أقدم/أغرب) مرفوضة ولا تستهلك ميزانية.
    assert db.persist_final_reply_text(eid, "المُبدَّل") is False
    item = db.get_inbox_item(eid)
    assert item.final_reply_text == "الأصلي"
    assert item.final_reply_attempts == 1
    assert item.final_reply_last_outcome == "found"
    db.close()


def test_recovery_path_uses_persisted_reply_without_fetch(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([], {"c9": [("رد جديد", None)]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    eid = _seed_pending_finished(db, clock)
    assert db.persist_final_reply_text(eid, "نص مُثبَّت مسبقًا") is True

    _tick(notifier)  # مسار الاسترجاع: المُثبَّت يتسلّم بصفر جلب

    assert len(bot.sent) == 1
    assert "نص مُثبَّت مسبقًا" in _texts(bot)[0]
    assert client.calls == []
    item = db.get_inbox_item(eid)
    assert item.delivery_status == "delivered"
    assert item.final_reply_attempts == 1
    assert item.final_reply_text == "نص مُثبَّت مسبقًا"
    db.close()


# --------------------------------------- F-02: فصل مواعيد الاسترجاع والتسليم


def test_retrieval_deadline_cannot_overwrite_delivery_deadline(tmp_path):
    db = Database(str(tmp_path / "f02.sqlite3"))
    eid = _bare_event(db)
    t_delivery = "2026-01-01T01:00:00+00:00"
    t_retrieval = "2026-01-01T00:05:00+00:00"
    db.set_inbox_retry_deadline(eid, t_delivery)
    db.record_final_reply_attempt(eid, outcome="missing", next_retry_at=t_retrieval)
    item = db.get_inbox_item(eid)
    assert item.next_retry_at == t_delivery  # موعد التسليم سليم لم يُدَس
    assert item.final_reply_next_retry_at == t_retrieval
    db.close()


def test_delivery_deadline_cannot_overwrite_retrieval_deadline(tmp_path):
    db = Database(str(tmp_path / "f02.sqlite3"))
    eid = _bare_event(db)
    t_delivery = "2026-01-01T01:00:00+00:00"
    t_retrieval = "2026-01-01T00:05:00+00:00"
    db.record_final_reply_attempt(eid, outcome="api_error", next_retry_at=t_retrieval)
    db.set_inbox_retry_deadline(eid, t_delivery)
    item = db.get_inbox_item(eid)
    assert item.final_reply_next_retry_at == t_retrieval
    assert item.next_retry_at == t_delivery
    db.close()


def test_list_due_requires_both_deadlines(tmp_path):
    clock = _FakeClock()
    db = Database(str(tmp_path / "f02.sqlite3"))
    eid = _bare_event(db)
    now = clock().isoformat()
    past = clock.iso_after(-3600)
    future = clock.iso_after(3600)

    # الاسترجاع متأخر والتسليم مستحق ⇒ مش مستحق.
    db.record_final_reply_attempt(eid, outcome="missing", next_retry_at=future)
    assert db.list_due_pending_inbox(now, kinds=("proactive",)) == []

    # التسليم متأخر والاسترجاع مستحق ⇒ مش مستحق.
    db.record_final_reply_attempt(eid, outcome="missing", next_retry_at=past)
    db.set_inbox_retry_deadline(eid, future)
    assert db.list_due_pending_inbox(now, kinds=("proactive",)) == []

    # الاتنين مستحقين ⇒ مستحق.
    db.set_inbox_retry_deadline(eid, past)
    due = db.list_due_pending_inbox(now, kinds=("proactive",))
    assert [it.id for it in due] == [eid]
    db.close()


def test_both_deadlines_survive_restart(tmp_path):
    path = str(tmp_path / "f02.sqlite3")
    db = Database(path)
    eid = _bare_event(db)
    db.set_inbox_retry_deadline(eid, "2026-01-01T01:00:00+00:00")
    db.record_final_reply_attempt(
        eid, outcome="missing", next_retry_at="2026-01-01T00:05:00+00:00"
    )
    db.close()

    db2 = Database(path)
    item = db2.get_inbox_item(eid)
    assert item.next_retry_at == "2026-01-01T01:00:00+00:00"
    assert item.final_reply_next_retry_at == "2026-01-01T00:05:00+00:00"
    db2.close()


# ------------------------------------------- F-03: سياسة موحدة في المسارين


def test_both_paths_share_retrieval_policy(tmp_path):
    # نفس الناتج (missing) في مسار `_process` ومسار `_deliver_pending_event`
    # ⇒ نفس الحالة المخزّنة بالضبط (سياسة واحدة `_resolve_final_reply`).
    results = {}
    for label, via_recovery in (("process", False), ("recovery", True)):
        clock = _FakeClock()
        client = ClassifiedClient(
            [] if via_recovery else [_conv("c1")], {"c1": [(None, "missing")]}
        )
        bot = FakeBot()
        notifier, db, _ = _make(tmp_path, client, bot, clock, name=f"{label}.sqlite3")
        if via_recovery:
            db.upsert_notification_state(
                "c1", status="running", notified_status="running", updated_at="t"
            )
            seq = db.note_transition(
                "c1", "finished", terminal=True, now=clock().isoformat()
            )
            db.add_inbox_event(
                "c1", "t", "proactive", "pmsg", clock().isoformat(),
                event_key=f"c1|proactive|{seq}", chat_id=1,
                transition_status="finished", transition_seq=seq,
            )
        else:
            _seed(db, "c1")
        _tick(notifier)
        item = _item(db, "c1")
        results[label] = (
            bot.sent, item.delivery_status, item.final_reply_attempts,
            item.final_reply_last_outcome,
            item.final_reply_next_retry_at is not None, list(client.calls),
        )
        db.close()
    assert results["process"] == results["recovery"] == (
        [], "pending", 1, "missing", True, ["c1"]
    )


# --------------------------------------------- F-06: فشل الكتابة وأمان الحجز


def test_recovery_persistence_failure_releases_claim_safely(tmp_path, monkeypatch):
    clock = _FakeClock()
    client = ClassifiedClient([], {"c9": [(None, "missing")]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    eid = _seed_pending_finished(db, clock)

    real_record = db.record_final_reply_attempt
    state = {"fail": True}

    def flaky(item_id, **kw):
        if state["fail"]:
            raise RuntimeError("disk full")
        return real_record(item_id, **kw)

    monkeypatch.setattr(db, "record_final_reply_attempt", flaky)

    _tick(notifier)
    item = db.get_inbox_item(eid)
    assert bot.sent == []
    assert item.delivery_status == "pending"
    # الحجز اتحرّر فورًا بالرمز بتاعنا — مش انتظار انتهاء الـ lease (5 دقائق):
    assert item.claim_token is None
    assert item.claim_at is None
    assert item.final_reply_attempts == 0  # الكتابة فشلت ⇒ العدّاد ما اتزودش

    # محاولة تانية (الكتابة سليمة دلوقتي) بتتأجل طبيعيًا بلا انتظار:
    state["fail"] = False
    _tick(notifier)
    item = db.get_inbox_item(eid)
    assert item.final_reply_attempts == 1
    assert item.final_reply_last_outcome == "missing"
    assert item.final_reply_next_retry_at is not None
    db.close()


def test_process_persistence_failure_sends_nothing_and_recovers(tmp_path, monkeypatch):
    clock = _FakeClock()
    client = ClassifiedClient(
        [_conv("c1")], {"c1": [(None, "missing"), ("الرد بعد الإصلاح", None)]}
    )
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    _seed(db, "c1")

    real_record = db.record_final_reply_attempt
    state = {"fail": True}

    def flaky(item_id, **kw):
        if state["fail"]:
            raise RuntimeError("disk full")
        return real_record(item_id, **kw)

    monkeypatch.setattr(db, "record_final_reply_attempt", flaky)

    _tick(notifier)
    assert bot.sent == []  # مفيش إرسال ولا نجاح كاذب عند فشل الكتابة
    item = _item(db, "c1")
    assert item.delivery_status == "pending"
    assert item.final_reply_attempts == 0
    assert db.get_notification_state("c1").notified_status == "running"

    state["fail"] = False
    _tick(notifier)  # الناتج التاني في الطابور found ⇒ إرسال طبيعي
    assert len(bot.sent) == 1
    assert "الرد بعد الإصلاح" in _texts(bot)[0]
    assert _item(db, "c1").delivery_status == "delivered"
    db.close()


def test_claim_release_is_token_guarded(tmp_path):
    db = Database(str(tmp_path / "f06.sqlite3"))
    eid = _bare_event(db)
    now = "2026-01-01T00:00:00+00:00"

    assert db.claim_pending_inbox(eid, "token-A", now) is True
    # تحرير برمز غلط (عامل منتهي/غريب) ما بيمسش حجز صاحب الحجز الحالي:
    db.clear_inbox_claim(eid, "token-B")
    assert db.get_inbox_item(eid).claim_token == "token-A"
    # المنافس ما يقدرش يحجز فوق الحجز القائم:
    assert db.claim_pending_inbox(eid, "token-B", now) is False
    # التحرير بالرمز الصح بيشتغل، وبعده الحجز متاح فورًا لعامل تاني:
    db.clear_inbox_claim(eid, "token-A")
    assert db.get_inbox_item(eid).claim_token is None
    assert db.claim_pending_inbox(eid, "token-C", now) is True
    db.close()


def test_stale_claim_recovered_after_lease_expiry(tmp_path):
    clock = _FakeClock()
    client = ClassifiedClient([], {"c9": [("بعد الـ lease", None)]})
    bot = FakeBot()
    notifier, db, _ = _make(tmp_path, client, bot, clock)
    eid = _seed_pending_finished(db, clock)
    # حجز أخده عامل وقع قبل ما يحرّره — عمره أطول من الـ lease (5 دقائق):
    stale_at = (clock() - timedelta(minutes=10)).isoformat()
    assert db.claim_pending_inbox(eid, "dead-token", stale_at) is True

    _tick(notifier)

    assert len(bot.sent) == 1
    assert "بعد الـ lease" in _texts(bot)[0]
    assert db.get_inbox_item(eid).delivery_status == "delivered"
    db.close()


# --------------------------------------------- F-05: حدود نافذة البحث (100)


def _limited_client(msg_items, action_items):
    """عميل حقيقي بمعالِج بيحترم `limit` زي السيرفر (أحدث N حدث) — لاختبار حدود
    نافذة `FINAL_REPLY_WINDOW` عند السطح الحقيقي للطلب."""
    import httpx

    from tests.test_openhands_client import make_client

    def handler(request):
        kind = request.url.params.get("kind__eq")
        limit = int(request.url.params.get("limit") or 0)
        items = msg_items if kind == "MessageEvent" else action_items
        return httpx.Response(200, json={"items": items[:limit]})

    return make_client(handler)


def test_final_reply_window_boundary():
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def ts(sec):
        return (base + timedelta(seconds=sec)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def build(n_agents, actions=()):
        # الأحدث أولًا كما يرجّع السيرفر (TIMESTAMP_DESC): agents ثم البرومبت أخيرًا.
        msgs = [_msg("agent", f"رسالة {i}", ts(i)) for i in range(n_agents, 0, -1)]
        msgs.append(_msg("user", "البرومت", ts(0)))
        return _limited_client(msgs, list(actions))

    # 99 رسالة agent + البرومبت = 100 حدث بالضبط ⇒ داخل النافذة، الأخير يُوجد.
    assert asyncio.run(build(99).get_final_reply_classified("c")) == (
        "رسالة 99", None,
    )
    # 100 رسالة agent ⇒ البرومبت بره النافذة (100 الأحدث كلهم agent) ⇒
    # مرشّح بلا أساس مقارنة ⇒ ambiguous وفشل مغلق (موثّق في F-05) — مش رد غلط.
    assert asyncio.run(build(100).get_final_reply_classified("c")) == (
        None, FINAL_REPLY_AMBIGUOUS,
    )
    # حتى FinishAction الصالح زمنيًا محتاج مرساة البرومبت داخل النافذة لنثبت
    # حداثته للدور الحالي — بلا برومبت في النافذة ⇒ ambiguous وفشل مغلق أيضًا
    # (نفس سياسة F-05 الموثّقة: لا اختيار بلا إثبات حداثة).
    fin = _finish("تقرير النهاية", ts(500))
    assert asyncio.run(build(100, [fin]).get_final_reply_classified("c")) == (
        None, FINAL_REPLY_AMBIGUOUS,
    )
    # وبوجود البرومبت داخل النافذة (99) الـ FinishAction الأحدث يفوز كالعادة.
    assert asyncio.run(build(99, [fin]).get_final_reply_classified("c")) == (
        "تقرير النهاية", None,
    )


# --------------------------------------------- F-07: اختيار الرد النهائي


def test_intermediate_then_final_answer_selected():
    # ترتيب نزولي كما يرجّع السيرفر فعليًا (TIMESTAMP_DESC): الأحدث أولًا —
    # الاختيار لازم يثبت على الأحدث ولا ينزل للوسيطة.
    client = _exchange_client(
        [_msg("agent", "الإجابة النهائية", "2026-01-01T00:03:00Z"),
         _msg("agent", "رسالة وسيطة", "2026-01-01T00:01:00Z"),
         _msg("user", "البرومت", "2026-01-01T00:00:00Z")],
        [],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        "الإجابة النهائية", None,
    )


def test_finish_action_selection_variants():
    # FinishAction أحدث من رسالة agent وسيطة ⇒ نص التقرير هو النهائي.
    c1 = _exchange_client(
        [_msg("user", "p", "2026-01-01T00:00:00Z"),
         _msg("agent", "وسيطة", "2026-01-01T00:01:00Z")],
        [_finish("تقرير النهاية", "2026-01-01T00:02:00Z")],
    )
    assert asyncio.run(c1.get_final_reply_classified("c")) == (
        "تقرير النهاية", None,
    )
    # FinishAction بنص فاضي ⇒ مش مرشّح؛ رسالة agent مؤهّلة أحدث من البرومبت تفوز.
    c2 = _exchange_client(
        [_msg("user", "p", "2026-01-01T00:00:00Z"),
         _msg("agent", "الرد الحقيقي", "2026-01-01T00:01:00Z")],
        [_finish("   ", "2026-01-01T00:02:00Z")],
    )
    assert asyncio.run(c2.get_final_reply_classified("c")) == (
        "الرد الحقيقي", None,
    )


def test_finish_preferred_on_timestamp_tie():
    client = _exchange_client(
        [_msg("user", "p", "2026-01-01T00:00:00Z"),
         _msg("agent", "رسالة", "2026-01-01T00:01:00Z")],
        [_finish("تقرير", "2026-01-01T00:01:00Z")],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == ("تقرير", None)


def test_agent_message_newer_than_finish_wins_by_timestamp():
    # سياسة موثّقة (F-07): الاختيار بالأحدث القابل للإثبات زمنيًا؛ FinishAction
    # يفوز عند التساوي فقط — مفيش تخمين هوية.
    client = _exchange_client(
        [_msg("user", "p", "2026-01-01T00:00:00Z"),
         _msg("agent", "رسالة لاحقة", "2026-01-01T00:03:00Z")],
        [_finish("تقرير", "2026-01-01T00:02:00Z")],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        "رسالة لاحقة", None,
    )


def test_malformed_identity_and_empty_content_classification():
    # رد بلا timestamp ⇒ مرشّح موجود لكن حداثته مش قابلة للإثبات ⇒ ambiguous.
    c1 = _exchange_client(
        [_msg("user", "p", "2026-01-01T00:00:00Z"), _msg("agent", "بلا وقت")], []
    )
    assert asyncio.run(c1.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_AMBIGUOUS,
    )
    # محتوى فاضي ⇒ مش مرشّح أصلًا ⇒ missing.
    c2 = _exchange_client(
        [_msg("user", "p", "2026-01-01T00:00:00Z"),
         _msg("agent", "   ", "2026-01-01T00:01:00Z")],
        [],
    )
    assert asyncio.run(c2.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_MISSING,
    )


def test_stale_finish_and_previous_run_text_rejected():
    # FinishAction من دور سابق (أقدم من برومبت الدور الحالي) ⇒ missing.
    c1 = _exchange_client(
        [_msg("user", "برومبت جديد", "2026-01-01T00:05:00Z")],
        [_finish("نهاية دور قديم", "2026-01-01T00:01:00Z")],
    )
    assert asyncio.run(c1.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_MISSING,
    )
    # نص دور فاشل سابق قبل البرومبت الحالي ⇒ عمره ما بيُختار نهائيًا للدور الحالي
    # (لا توجد علامات خطأ منفصلة في النموذج — الحداثة وحدها هي الحكم).
    c2 = _exchange_client(
        [_msg("agent", "خطأ الدور السابق", "2026-01-01T00:01:00Z"),
         _msg("user", "إعادة المحاولة", "2026-01-01T00:02:00Z")],
        [],
    )
    assert asyncio.run(c2.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_MISSING,
    )
    assert asyncio.run(c2.get_final_reply("c")) is None


def test_reply_at_exact_prompt_timestamp_rejected():
    client = _exchange_client(
        [_msg("user", "p", "2026-01-01T00:00:00Z"),
         _msg("agent", "نفس اللحظة", "2026-01-01T00:00:00Z")],
        [],
    )
    assert asyncio.run(client.get_final_reply_classified("c")) == (
        None, FINAL_REPLY_MISSING,
    )
