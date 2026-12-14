"""Independent adversarial probes for the Watcher ("تابع") lifecycle.

Real handler / Database / Watcher / outbox code; temp SQLite files; fake
OpenHands client and fake Telegram bot. No network. Run from the repo copy:
    PYTHONPATH=. python ../harness/adversarial.py
Each probe prints what actually happened; it does not assert the "nice" outcome.
"""
from __future__ import annotations

import asyncio
import sqlite3
import tempfile
from pathlib import Path

import bot.handlers as h
from bot import outbox
from bot.db import Database
from bot.watcher import Watcher
from tests.test_handlers import DetailClient, _cb_update, _ctx_with

CID, NOW = "c1", "2026-12-14T00:00:00+00:00"


class Client(DetailClient):
    def __init__(self, state="running"):
        super().__init__({"id": CID, "title": "chat", "execution_status": state})
        self.on_auth = None          # sync callback, fired once inside authorization
        self.on_reply_since = None   # async callback, fired inside watcher await
        self.report = "report"

    async def get_current_user(self):
        cb, self.on_auth = self.on_auth, None
        if cb:
            cb()
        return {"id": self.OWNER_UUID}

    async def get_last_reply(self, cid):
        return "done"

    async def get_reply_since(self, cid, since):
        cb, self.on_reply_since = self.on_reply_since, None
        if cb:
            await cb()
        return self.report

    def set(self, state):
        self._conv["execution_status"] = state


def env(state="running"):
    client = Client(state)
    ctx = _ctx_with(Path(tempfile.mkdtemp()), client)
    return client, ctx, ctx.bot_data["db"]


_uid = [9000]


async def press(ctx, kind="watch"):
    _uid[0] += 1
    u = _cb_update(1, f"{kind}:{CID}")
    u.update_id = _uid[0]
    fn = h.watch_conversation if kind == "watch" else h.unwatch_conversation
    await fn(u, ctx)
    return u.callback_query.edits[-1], ctx.bot_data["db"].update_outcome(u.update_id)


def snap(db):
    w, g = db.get_watch_snapshot(CID)
    if w is None:
        return f"row=None gen={g}"
    return (f"row(last_state={w.last_state}, report_state={w.report_state}, "
            f"seq={w.watch_seq[:6]}, chat={w.chat_id}) gen={g}")


async def ticks(client, db, ctx, n=2):
    w = Watcher(client, db, ctx.bot, chat_id=99)
    for _ in range(n):
        await w.tick()
    return len(ctx.bot.sent)


def out(name, *parts):
    print(f"[{name}] " + " | ".join(str(p) for p in parts))


async def s1():
    c, x, db = env("finished")
    r = await press(x)
    out("S1 terminal-before-press", r, snap(db), "sent", await ticks(c, db, x))


async def s2():
    c, x, db = env()
    await press(x)
    before = snap(db)
    r = await press(x)
    out("S2 existing watch, press again", r, before, "->", snap(db))


async def s_auth(name, seed, action):
    c, x, db = env()
    if seed:
        db.add_watched(CID, "chat", chat_id=99)
        db.set_last_state(CID, "running")
    c.on_auth = lambda: action(db)
    r = await press(x)
    after = snap(db)
    c.set("finished")
    out(name, r, after, "sent after terminal", await ticks(c, db, x))


def add(db, state="finished"):
    db.add_watched(CID, "chat", chat_id=99)
    db.set_last_state(CID, state)


async def s8():
    for existing in (False, True):
        c, x, db = env()
        if existing:
            add(db, "running")
        gate, n = asyncio.Event(), [0]

        async def gc(ids, orig=c.get_conversations):
            n[0] += 1
            if n[0] >= 2:
                gate.set()
            await gate.wait()
            return await orig(ids)

        c.get_conversations = gc
        a, b = await asyncio.gather(press(x), press(x))
        out(f"S8/S14 two concurrent presses existing={existing}", a, b, snap(db))


async def s9():
    c, x, db = env()
    pending = {}
    c.on_auth = lambda: db.remove_watched(CID)  # unwatch while no row exists yet
    r = await press(x)
    out("S9a unwatch(no row) during auth", r, snap(db))


async def s11():
    for target in ("_bump_watch_generation_nocommit", "mark_update_outcome",
                   "_set_last_state_nocommit"):
        c, x, db = env()
        orig = getattr(db, target)

        def boom(*a, **k):
            raise sqlite3.OperationalError("disk I/O error")

        setattr(db, target, boom)
        try:
            await press(x)
            res = "no exception"
        except sqlite3.OperationalError as e:
            res = f"raised {e}"
        setattr(db, target, orig)
        out(f"S11 fail in {target}", res, snap(db), "in_tx", db._conn.in_transaction)


async def s13():
    c, x, db = env()
    await press(x)
    c.set("finished")
    w = Watcher(c, db, x.bot, chat_id=99)
    await asyncio.gather(w.tick(), w.tick())
    out("S13a two overlapping ticks on ONE watcher", "sent", len(x.bot.sent))
    await w.tick()
    out("S13b later tick", "sent", len(x.bot.sent), snap(db))


def hook_send(x, coro_factory):
    orig = x.bot.send_message
    fired = [False]

    async def send(*a, **k):
        if not fired[0]:
            fired[0] = True
            await coro_factory()
        return await orig(*a, **k)

    x.bot.send_message = send


async def e1():
    """Legacy watch: chat finishes, watcher is sending; chat resumed (web UI) and
    user presses watch again before the send returns."""
    c, x, db = env()
    await press(x)
    c.set("finished")
    seen = {}

    async def during():
        c.set("running")
        seen["reply"] = await press(x)
        seen["snap"] = snap(db)

    hook_send(x, during)
    w = Watcher(c, db, x.bot, chat_id=99)
    await w.tick()
    out("E1 re-watch while watcher is sending", "handler said", seen["reply"],
        "then", seen["snap"], "after watcher resumed:", snap(db))
    c.set("finished")
    await w.tick()
    out("E1 second completion", "total messages", len(x.bot.sent))


async def e2():
    """Submitted-prompt watch: a new prompt is completed (same DB calls as
    outbox._complete_outbox) while the watcher is sending the previous report."""
    c, x, db = env()
    db.add_watched(CID, "chat", chat_id=99)
    db.set_last_state(CID, "running")
    db.mark_submitted(CID, NOW)
    c.set("finished")

    async def new_prompt():
        db.add_watched(CID, "chat", 99)
        db.set_last_state(CID, "running")
        db.mark_submitted(CID, "2026-12-14T00:05:00+00:00")
        c.set("running")
        print("      E2 new prompt registered:", snap(db))

    hook_send(x, new_prompt)
    w = Watcher(c, db, x.bot, chat_id=99)
    await w.tick()
    out("E2 after old delivery returned", snap(db))
    await w.tick()
    out("E2 next tick (new task still running)", snap(db))
    c.set("finished")
    await w.tick()
    out("E2 new task finished", "total messages", len(x.bot.sent), "(expected 2)")


async def e3():
    """Stale missing-counter: unwatch, then watch again through the handler."""
    c, x, db = env()
    w = Watcher(c, db, x.bot, chat_id=99)
    x.bot_data["watcher"] = w
    await press(x)
    saved = dict(c._conv)
    c._conv = None
    await w.tick(); await w.tick()
    c._conv = saved
    await press(x, "unwatch")
    await press(x)
    c._conv = None
    await w.tick()
    out("E3 ONE omission after re-watch", "messages", len(x.bot.sent), snap(db),
        "(a fresh watch needs 3 omissions)")


async def e4():
    """Unconfirmed remote deletion, then an old watch button is pressed."""
    c, x, db = env()
    db.begin_remote_deletion(CID, NOW)
    db.set_remote_deletion_state(CID, db.REMOTE_UNCERTAIN, NOW)
    before = db.remote_deletion_state(CID), db.list_pending_remote_deletions()
    r = await press(x)
    out("E4 watch on 'uncertain' deletion", r, "before", before, "after",
        db.remote_deletion_state(CID), db.list_pending_remote_deletions(), "deleted?",
        db.is_deleted(CID))


async def e5():
    """Snapshot atomicity against a writer on a second connection."""
    path = str(Path(tempfile.mkdtemp()) / "mc.sqlite3")
    a, b = Database(path), Database(path)
    a.add_watched(CID, "chat", 99)
    _, gen = a.get_watch_snapshot(CID)
    b.remove_watched(CID)
    ok = a.add_watched_and_record_outcome(
        CID, "chat", 99, "running", None, NOW, "durable_completed",
        new_lifecycle=False, expected_watch_generation=gen)
    out("E5 second-connection delete between snapshot and write", "written?", ok, snap(a))


async def main():
    await s1(); await s2()
    await s_auth("S3 create (newer finished) during auth", False, add)
    await s_auth("S4 create+delete during auth", False,
                 lambda d: (add(d), d.remove_watched(CID)))
    await s_auth("S5 delete existing during auth", True, lambda d: d.remove_watched(CID))
    await s_auth("S6 create+delete+recreate during auth", False,
                 lambda d: (add(d), d.remove_watched(CID), add(d)))
    await s_auth("S7/S12 newer terminal state on existing row", True,
                 lambda d: d.set_last_state(CID, "error"))
    await s8(); await s9()
    await s_auth("S10a delete_conversation during auth (no row)", False,
                 lambda d: d.delete_conversation(CID, NOW))
    await s_auth("S10b delete_conversation during auth (existing)", True,
                 lambda d: d.delete_conversation(CID, NOW))
    await s_auth("S10c delete then recreate (reengage) during auth", False,
                 lambda d: (d.delete_conversation(CID, NOW),
                            d.add_watched(CID, "chat", 99, reengage=True)))
    await s11(); await s13()
    await e1(); await e2(); await e3(); await e4(); await e5()


if __name__ == "__main__":
    asyncio.run(main())
