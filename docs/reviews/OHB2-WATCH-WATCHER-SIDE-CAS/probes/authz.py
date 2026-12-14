import asyncio
import bot.handlers as h
from adversarial import CID, env, snap
from tests.test_handlers import _cb_update

async def go(label, user=1, chat_type="private", owner=None, data=CID):
    c, x, db = env()
    if owner:
        c._conv["created_by_user_id"] = owner
    u = _cb_update(user, f"watch:{data}"); u.update_id = 1
    u.effective_chat.type = chat_type
    await h.watch_conversation(u, x)
    print(f"[{label}] row={db.get_watched(data) is not None} edits={u.callback_query.edits[-1:]}")

async def main():
    await go("stranger", user=777)
    await go("group chat", chat_type="group")
    await go("foreign conversation", owner="someone-else")
    await go("malformed id", data="../x")
asyncio.run(main())
