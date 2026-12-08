"""R-02 — سحب مراجع callback المُقيَّد في مسارات الـhandlers (N-05 موسَّعًا).

المراجع بتتصدر أثناء بناء اللوحة، والتسليم بيحصل بعدين. لو البناء فشل (أو اتلغى)
**قبل** أي `await` لتيليجرام، يبقى عدم التسليم **مُبرهَن** ⇒ لازم المراجع الصادرة
تتسحب. لو الفشل حصل بعد الـ`await`، النتيجة **غامضة** (تيليجرام ممكن يكون نفّذ)
⇒ المراجع تفضل لحد انتهاء الـTTL.

الاختبارات دي بتشغّل الـhandlers الحقيقية وبتتحقق من **صفوف القاعدة** فعلًا، وبتغطي
الخمسة مواقع إصدار: `_conversation_actions_or_files`، `_open_conversation_view`،
`watch_conversation`، `show_status`، `show_cost`.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from telegram.error import TelegramError

import bot.handlers as h
import bot.keyboards as kb
from bot.db import Database
from tests import cb_refs

OWNER_ID = 1
OWNER_UUID = "owner-uuid-123"
CID = "a" * 32
CONV = {
    "id": CID,
    "title": "شات",
    "execution_status": "running",
    "sandbox_status": "RUNNING",
    "created_by_user_id": OWNER_UUID,
}


# ------------------------------------------------------------------ harness
class Cfg:
    def __init__(self, allowed=OWNER_ID):
        self.allowed_telegram_ids = frozenset({allowed})
        self.owner_id = allowed
        self.mini_app_enabled = False
        self.mini_app_url = ""

    def is_allowed(self, user_id):
        return user_id in self.allowed_telegram_ids


class Client:
    def __init__(self, conv=CONV):
        self.conv = conv

    async def get_conversations(self, ids):
        return [self.conv] if self.conv else []

    async def get_current_user(self):
        return {"id": OWNER_UUID}

    async def get_last_exchange(self, cid):
        return ("برومت", "رد")


class Bot:
    """بوت مموّه: التسليم بيفشل لو `fail_delivery`."""

    def __init__(self, *, fail_delivery=False):
        self.fail_delivery = fail_delivery
        self.sent = []
        self.edits = []

    async def send_message(self, chat_id=None, text=None, **kw):
        if self.fail_delivery:
            raise TelegramError("network died")
        self.sent.append(text)

    async def reply_text(self, text, **kw):
        if self.fail_delivery:
            raise TelegramError("network died")
        self.sent.append(text)
        return SimpleNamespace(chat_id=99, message_id=500)

    async def edit_message_text(self, **kw):
        if self.fail_delivery:
            raise TelegramError("network died")
        self.edits.append(kw)


class CQ:
    def __init__(self, data):
        self.data = data
        self.message = SimpleNamespace(chat_id=99, message_id=500)
        self.answers = 0
        self.edits = []

    async def answer(self):
        self.answers += 1

    async def edit_message_text(self, text=None, **kw):
        self.edits.append(text)


def make_ctx(tmp_path, *, client=None, bot=None, cfg=None):
    ctx = SimpleNamespace()
    ctx.bot_data = {
        "config": cfg or Cfg(),
        "db": Database(str(tmp_path / "r02.sqlite3")),
        "client": client or Client(),
    }
    ctx.bot = bot or Bot()
    return ctx


def make_update(q=None, *, message=None):
    return SimpleNamespace(
        update_id=1,
        effective_user=SimpleNamespace(id=OWNER_ID),
        effective_chat=SimpleNamespace(id=99, type="private"),
        callback_query=q,
        message=message,
    )


def _count(db):
    return db.count_callback_refs()


def _live_tokens(db):
    rows = db._conn.execute("SELECT token FROM callback_refs").fetchall()
    return {row["token"] for row in rows}


def _patch_render(monkeypatch, *, issue=2, exc=None):
    """يخلّي بناء اللوحة يصدر `issue` مراجع ثم يرمي الاستثناء المطلوب.

    `kb.preview_ref` (لوحة المعاينة المستخدمة في البصمة) بتمرّ عادي، فالاختبار
    بيستهدف بناء لوحة التسليم الحقيقية بس.
    """
    real = kb.conversation_actions
    created = []

    def wrapper(*args, refs=None, **kwargs):
        if refs is kb.preview_ref:
            return real(*args, refs=refs, **kwargs)
        for scope in ("status", "cost", "full")[:issue]:
            created.append(refs(scope))
        raise (exc or ValueError)("simulated render failure")

    monkeypatch.setattr(kb, "conversation_actions", wrapper)
    return created


# ------------------------------------------------------- site 1: actions_or_files
def test_r02_site_actions_or_files_render_failure_retracts(tmp_path, monkeypatch):
    ctx = make_ctx(tmp_path)
    created = _patch_render(monkeypatch, issue=2)

    # الفشل بيتمسّك هنا ويحوّل للوحة الملفات البديلة — لكن المراجع لازم تتسحب.
    markup = h._conversation_actions_or_files(
        ctx, CID, files_cb="fbo:tok", telegram_id=OWNER_ID
    )
    assert markup is not None
    assert len(created) == 2
    assert _count(ctx.bot_data["db"]) == 0
    assert _live_tokens(ctx.bot_data["db"]) == set()


def test_r02_site_actions_or_files_success_keeps_refs(tmp_path):
    """بدون فشل: المراجع بتفضل (السلوك الطبيعي مااتغيّرش)."""
    ctx = make_ctx(tmp_path)
    h._conversation_actions_or_files(ctx, CID, files_cb="fbo:tok", telegram_id=OWNER_ID)
    # بلا رد ⇒ عائلتان فقط (status, cost) — القيمة مقيسة من الباني الحقيقي.
    assert _count(ctx.bot_data["db"]) == 2


# ------------------------------------------------------------ site 2: open view
def _open(tmp_path, *, monkeypatch=None, bot=None, client=None):
    ctx = make_ctx(tmp_path, client=client, bot=bot or Bot())
    msg = SimpleNamespace(chat_id=99, message_id=500, reply_text=ctx.bot.reply_text)
    upd = make_update(message=msg)
    asyncio.run(h._open_conversation_view(upd, ctx, CID))
    return ctx


def test_r02_site_open_render_failure_retracts(tmp_path, monkeypatch):
    ctx = make_ctx(tmp_path)
    created = _patch_render(monkeypatch, issue=2)
    msg = SimpleNamespace(chat_id=99, message_id=500, reply_text=ctx.bot.reply_text)
    with pytest.raises(ValueError):
        asyncio.run(h._open_conversation_view(make_update(message=msg), ctx, CID))
    assert len(created) == 2
    assert _count(ctx.bot_data["db"]) == 0


def test_r02_site_open_cancellation_before_delivery_retracts(tmp_path, monkeypatch):
    ctx = make_ctx(tmp_path)
    created = _patch_render(monkeypatch, issue=2, exc=asyncio.CancelledError)
    msg = SimpleNamespace(chat_id=99, message_id=500, reply_text=ctx.bot.reply_text)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(h._open_conversation_view(make_update(message=msg), ctx, CID))
    assert len(created) == 2
    assert _count(ctx.bot_data["db"]) == 0


def test_r02_site_open_ambiguous_delivery_retains_refs(tmp_path):
    """فشل التسليم بعد الـawait غامض ⇒ المراجع تفضل (مفيش سحب)."""
    ctx = _open(tmp_path, bot=Bot(fail_delivery=True))
    assert _count(ctx.bot_data["db"]) > 0


def test_r02_site_open_success_keeps_refs(tmp_path):
    ctx = _open(tmp_path)
    assert _count(ctx.bot_data["db"]) == 4  # فيه رد ⇒ 4 عائلات
    assert ctx.bot.sent


# ---------------------------------------------------------------- site 3: watch
def _watch(tmp_path, *, monkeypatch=None, bot=None):
    ctx = make_ctx(tmp_path, bot=bot or Bot())
    q = CQ(f"watch:{CID}")
    asyncio.run(h.watch_conversation(make_update(q), ctx))
    return ctx


def test_r02_site_watch_render_failure_retracts(tmp_path, monkeypatch):
    ctx = make_ctx(tmp_path)
    created = _patch_render(monkeypatch, issue=2)
    q = CQ(f"watch:{CID}")
    with pytest.raises(ValueError):
        asyncio.run(h.watch_conversation(make_update(q), ctx))
    assert len(created) == 2
    assert _count(ctx.bot_data["db"]) == 0


def test_r02_site_watch_ambiguous_delivery_retains_refs(tmp_path):
    ctx = _watch(tmp_path, bot=Bot(fail_delivery=True))
    assert _count(ctx.bot_data["db"]) > 0


def test_r02_site_watch_success_keeps_refs(tmp_path):
    ctx = _watch(tmp_path)
    assert _count(ctx.bot_data["db"]) == 2  # لوحة المتابعة بلا رد ⇒ عائلتان


# ------------------------------------------------------- sites 4/5: status, cost
def _run_scoped(tmp_path, scope, *, monkeypatch=None, bot=None):
    ctx = make_ctx(tmp_path, bot=bot or Bot())
    db = ctx.bot_data["db"]
    payload = f"{scope}:" + cb_refs.issue_ref(db, scope, CID, OWNER_ID)
    q = CQ(payload)
    handler = h.show_status if scope == "status" else h.show_cost
    asyncio.run(handler(make_update(q), ctx))
    return ctx, payload


@pytest.mark.parametrize("scope,site", [("status", "show_status"), ("cost", "show_cost")])
def test_r02_site_status_cost_render_failure_retracts(tmp_path, monkeypatch, scope, site):
    ctx = make_ctx(tmp_path)
    created = _patch_render(monkeypatch, issue=2)
    db = ctx.bot_data["db"]
    payload = f"{scope}:" + cb_refs.issue_ref(db, scope, CID, OWNER_ID)
    consumed_token = payload.split(":", 1)[1]

    with pytest.raises(ValueError):
        asyncio.run(
            (h.show_status if scope == "status" else h.show_cost)(
                make_update(CQ(payload)), ctx
            )
        )

    assert len(created) == 2
    # المراجع الجديدة اتسحبت، والرمز المستهلك (اللي فتح الشاشة) اتحفظ كأثر.
    live = _live_tokens(db)
    assert set(created).isdisjoint(live)
    assert db.lookup_callback_ref(consumed_token) is not None
    assert db.lookup_callback_ref(consumed_token)["consumed_at"] is not None
    assert _count(db) == 1


@pytest.mark.parametrize("scope", ["status", "cost"])
def test_r02_site_status_cost_ambiguous_delivery_retains_refs(tmp_path, scope):
    ctx, payload = _run_scoped(tmp_path, scope, bot=Bot(fail_delivery=True))
    db = ctx.bot_data["db"]
    # المستهلك + المراجع الجديدة اللي اتبنت قبل فشل التسليم.
    assert _count(db) > 1


@pytest.mark.parametrize("scope", ["status", "cost"])
def test_r02_site_status_cost_success_keeps_refs(tmp_path, scope):
    ctx, _payload = _run_scoped(tmp_path, scope)
    # 1 = الرمز المستهلك اللي فتح الشاشة، 2 = عائلتا اللوحة الجديدة (بلا رد).
    assert _count(ctx.bot_data["db"]) == 3


# ------------------------------------------------------- scoped-retraction safety
def test_r02_retraction_never_touches_foreign_refs(tmp_path, monkeypatch):
    """مرجع مالك/محادثة/نطاق تاني مايتأثرش بالسحب."""
    ctx = make_ctx(tmp_path)
    db = ctx.bot_data["db"]
    foreign_owner = db.issue_callback_ref(CID, 999, "status")
    foreign_conv = db.issue_callback_ref("b" * 32, OWNER_ID, "status")
    foreign_scope = db.issue_callback_ref(CID, OWNER_ID, "cost")

    _patch_render(monkeypatch, issue=2)
    msg = SimpleNamespace(chat_id=99, message_id=500, reply_text=ctx.bot.reply_text)
    with pytest.raises(ValueError):
        asyncio.run(h._open_conversation_view(make_update(message=msg), ctx, CID))

    live = _live_tokens(db)
    assert {foreign_owner, foreign_conv, foreign_scope} <= live
    assert _count(db) == 3


def test_r02_retraction_skips_consumed_token(tmp_path):
    """`discard_callback_ref` مايمسحش رمزًا مستهلكًا — الأثر اللي اتنفّذ يفضل."""
    ctx = make_ctx(tmp_path)
    db = ctx.bot_data["db"]
    token = db.issue_callback_ref(CID, OWNER_ID, "status")
    db._conn.execute(
        "UPDATE callback_refs SET consumed_at = ? WHERE token = ?", (1.0, token)
    )
    db._conn.commit()

    batch = h._IssuedRefs(ctx, CID, OWNER_ID)
    batch.issued.append(("status", token))
    assert batch.retract() == 0
    assert db.lookup_callback_ref(token) is not None


def test_r02_failure_before_issuance_creates_no_refs(tmp_path, monkeypatch):
    """فشل قبل الإصدار خالص ⇒ صفر صفوف (مفيش سحب مطلوب)."""
    ctx = make_ctx(tmp_path)

    def boom(*args, **kwargs):
        raise ValueError("failed before any ref")

    monkeypatch.setattr(kb, "conversation_actions", boom)
    msg = SimpleNamespace(chat_id=99, message_id=500, reply_text=ctx.bot.reply_text)
    with pytest.raises(ValueError):
        asyncio.run(h._open_conversation_view(make_update(message=msg), ctx, CID))
    assert _count(ctx.bot_data["db"]) == 0


def test_r02_partial_issuance_retracts_only_created(tmp_path, monkeypatch):
    """إصدار جزئي ثم فشل ⇒ يتسحب اللي اتصدر بس، مش أي حاجة تانية."""
    ctx = make_ctx(tmp_path)
    db = ctx.bot_data["db"]
    pre_existing = db.issue_callback_ref(CID, OWNER_ID, "status")

    created = _patch_render(monkeypatch, issue=1)
    msg = SimpleNamespace(chat_id=99, message_id=500, reply_text=ctx.bot.reply_text)
    with pytest.raises(ValueError):
        asyncio.run(h._open_conversation_view(make_update(message=msg), ctx, CID))

    assert len(created) == 1
    assert db.lookup_callback_ref(created[0]) is None
    assert db.lookup_callback_ref(pre_existing) is not None
    assert _count(db) == 1
