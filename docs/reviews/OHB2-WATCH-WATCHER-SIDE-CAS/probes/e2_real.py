"""E2 through the REAL outbox completion path, then the REAL Notifier."""
import asyncio, sys
sys.path.insert(0, "../harness")
from adversarial import CID, NOW, env, snap, hook_send
from bot import outbox
from bot.db import OUTBOX_SENDING
from bot.notifier import Notifier
from bot.watcher import Watcher


EARLY = [False]


async def run(notifier_sees_running: bool, send_fails=False):
    c, x, db = env("running")
    db.add_watched(CID, "chat", chat_id=99)
    db.set_last_state(CID, "running")
    db.mark_submitted(CID, NOW)
    watcher = Watcher(c, db, x.bot, chat_id=99)
    notifier = Notifier(c, db, x.bot, chat_id=99, interval=25)
    watcher.set_owner_delivery(
        lambda cid, st, now: db.record_notification_sent(cid, st, now))

    async def search(*a, **k):
        return [dict((await c.get_conversations([CID]))[0])]

    c.set("finished")

    async def new_prompt():
        now = outbox.now_iso()
        oid = db.add_outbox(CID, 99, "next prompt", now)
        db.set_outbox_status(oid, OUTBOX_SENDING, now)
        assert db.complete_outbox_sent(oid, now, chat_id=99, conversation_id=CID,
            title="chat", last_state="running", submitted_at=now, notice_text="SENT+WATCHING")
        c.set("running")
        await outbox._complete_outbox(db, x.bot, db.get_completion_pending("outbox", oid))
        print("   after real _complete_outbox:", snap(db))

    if EARLY[0]:
        c.on_reply_since = new_prompt   # during the OpenHands report fetch
    else:
        hook_send(x, new_prompt)
    await watcher.tick()
    print("   old delivery returned:", snap(db))
    await watcher.tick()
    print("   next watcher tick:", snap(db), "| notif state:", db.get_notification_state(CID))
    before = len(x.bot.sent)
    if notifier_sees_running:
        await notifier._process((await search())[0], False, db.get_notifications_enabled(), outbox.now_iso())
    c.set("finished")
    await watcher.tick()
    after_w = len(x.bot.sent) - before
    await notifier._process((await search())[0], False, db.get_notifications_enabled(), outbox.now_iso())
    print(f"RESULT notifier_sees_running={notifier_sees_running}: watcher msgs for new task="
          f"{after_w}, notifier msgs={len(x.bot.sent) - before - after_w}")

async def main():
    await run(False)
    await run(True)
    EARLY[0] = True
    print('--- new prompt lands during get_reply_since (before the Telegram send)')
    await run(False)

asyncio.run(main())
