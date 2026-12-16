"""OHB2-FILE-SENDING: focused tests for the isolated Agent Server upload path."""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

import httpx
import pytest

from bot import agent_files
from bot.attachments import StagingError, StagingStore
from bot.db import Database


OWNER = 4242
CHAT = OWNER
CID = "c" * 32
NOW = datetime.now(timezone.utc)
NOW_ISO = NOW.isoformat()
ALLOWED_HOSTS = ("agent.example.com",)
RESOLVED = ("93.184.216.34",)


def _resolve(_host: str) -> tuple[str, ...]:
    return RESOLVED


def _conv(exposed: list[dict] | None = None) -> dict:
    return {
        "id": CID,
        "sandbox_id": "sandbox_1",
        "sandbox_status": "RUNNING",
        "sandbox": {
            "id": "sandbox_1",
            "status": "RUNNING",
            "session_api_key": "s" * 32,
            "exposed_urls": exposed
            if exposed is not None
            else [
                {"name": "OTHER", "url": "https://evil.example"},
                {"name": "AGENT_SERVER", "url": "https://agent.example.com"},
            ],
        },
    }


def test_discover_agent_access_selects_only_agent_server() -> None:
    access = agent_files.discover_agent_access(_conv(), CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)
    assert access.base_url == "https://agent.example.com"
    assert access.session_api_key == "s" * 32
    assert access.sandbox_id == "sandbox_1"


@pytest.mark.parametrize(
    "conv",
    [
        {},
        {"id": CID},
        {"id": CID, "sandbox": {"status": "RUNNING"}},
        {"id": CID, "sandbox": {"status": "RUNNING", "exposed_urls": []}},
        {
            "id": CID,
            "sandbox": {
                "status": "RUNNING",
                "exposed_urls": [
                    {"name": "AGENT_SERVER", "url": "https://a.example.com"},
                    {"name": "AGENT_SERVER", "url": "https://b.example.com"},
                ],
            },
        },
        {"id": "wrong", "sandbox": _conv()["sandbox"]},
    ],
)
def test_discover_agent_access_rejects_missing_duplicate_or_wrong_conversation(conv) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(conv, CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)


@pytest.mark.parametrize(
    "url",
    [
        "http://agent.example",
        "https://user:pass@agent.example",
        "https://agent.example.com/path?q=1",
        "https://agent.example.com/path#frag",
        "https://agent.example.com/../escape",
        "https://agent.example.com:0",
        "https://agent.example.com:99999",
        "https://agent.example.com:8443",
        "ftp://agent.example",
        "https:///missing-host",
    ],
)
def test_discover_agent_access_rejects_unsafe_urls(url) -> None:
    conv = _conv([{"name": "AGENT_SERVER", "url": url}])
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(conv, CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)


def test_discover_agent_access_rejects_invalid_session_key() -> None:
    conv = _conv()
    conv["sandbox"]["session_api_key"] = "bad key"
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(conv, CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)


def test_discover_agent_access_supports_conversation_url_and_top_level_key() -> None:
    conv = {
        "id": CID,
        "conversation_url": f"https://agent.example.com/api/conversations/{CID}",
        "session_api_key": "s" * 32,
    }
    access = agent_files.discover_agent_access(conv, CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)
    assert access.base_url == "https://agent.example.com"
    assert access.session_api_key == "s" * 32
    assert access.sandbox_id == ""


def test_build_remote_path_sanitizes_untrusted_name() -> None:
    path = agent_files.build_remote_path(CID, "batch_1", 1, "../../secret name.txt")
    assert path.startswith(f"/workspace/uploads/{CID}/batch_1/01-")
    assert ".." not in path
    assert " " not in path
    assert path.endswith(".txt")


@pytest.mark.parametrize("name", [None, "", ".", "..", "a/b", "a\\b", "x" * 300])
def test_build_remote_path_rejects_or_sanitizes_invalid_names(name) -> None:
    path = agent_files.build_remote_path(CID, "batch_1", 1, name)
    assert path.startswith(f"/workspace/uploads/{CID}/batch_1/01-")
    assert "/../" not in path


def test_upload_file_sends_exact_bytes_and_key_query_without_authorization() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"success": True, "file_size": 5})

    async def run() -> None:
        access = agent_files.AgentAccess(
            base_url="https://agent.example.com",
            session_api_key="k" * 32,
            sandbox_id="sandbox_1",
            allowed_hosts=ALLOWED_HOSTS,
            resolved_addresses=RESOLVED,
        )
        await agent_files._upload_file_with_test_transport(
            access,
            "/workspace/uploads/c/b/01-a.txt",
            b"hello",
            transport=httpx.MockTransport(handler),
        )

    asyncio.run(run())
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "POST"
    assert request.url.path == "/api/file/upload"
    assert request.url.params["path"] == "/workspace/uploads/c/b/01-a.txt"
    assert "session_api_key" not in request.url.params
    assert "authorization" not in request.headers
    assert request.headers["X-Session-API-Key"] == "k" * 32
    assert request.headers["content-type"].startswith("multipart/form-data")
    assert b"hello" in request.content


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"success": False}),
        httpx.Response(200, json={"success": True, "file_size": 4}),
        httpx.Response(302, headers={"location": "https://evil.example"}),
        httpx.Response(401),
        httpx.Response(500),
    ],
)
def test_upload_file_rejects_bad_responses(response) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return response

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)):
            await agent_files._upload_file_with_test_transport(
                agent_files.AgentAccess(
                    base_url="https://agent.example.com",
                    session_api_key="k" * 32,
                    sandbox_id="sandbox_1",
                    allowed_hosts=ALLOWED_HOSTS,
                    resolved_addresses=RESOLVED,
                ),
                "/workspace/uploads/c/b/01-a.txt",
                b"hello",
                transport=httpx.MockTransport(handler),
            )

    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(run())


def test_upload_file_maps_timeout_to_transient_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)):
            await agent_files._upload_file_with_test_transport(
                agent_files.AgentAccess(
                    base_url="https://agent.example.com",
                    session_api_key="k" * 32,
                    sandbox_id="sandbox_1",
                    allowed_hosts=ALLOWED_HOSTS,
                    resolved_addresses=RESOLVED,
                ),
                "/workspace/uploads/c/b/01-a.txt",
                b"hello",
                transport=httpx.MockTransport(handler),
            )

    with pytest.raises(agent_files.AgentUploadError) as exc_info:
        asyncio.run(run())
    assert exc_info.value.transient is True


def test_upload_file_rejects_empty_or_oversized_payload_without_request() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"success": True, "file_size": 1})

    async def run(data: bytes) -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)):
            await agent_files._upload_file_with_test_transport(
                agent_files.AgentAccess(
                    base_url="https://agent.example.com",
                    session_api_key="k" * 32,
                    sandbox_id="sandbox_1",
                    allowed_hosts=ALLOWED_HOSTS,
                    resolved_addresses=RESOLVED,
                ),
                "/workspace/uploads/c/b/01-a.txt",
                data,
                transport=httpx.MockTransport(handler),
            )

    for data in (b"", b"x" * (agent_files.MAX_REMOTE_FILE_BYTES + 1)):
        with pytest.raises(agent_files.AgentUploadError):
            asyncio.run(run(data))
    assert calls == 0


def test_staging_store_read_checks_size_and_rejects_symlink(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.root.mkdir(parents=True)
    token = "token_1"
    (store.root / token).write_bytes(b"abc")

    assert store.read(token, 3) == b"abc"
    with pytest.raises(StagingError):
        store.read(token, 4)
    with pytest.raises(StagingError):
        store.read("../" + token, 3)
    with pytest.raises(StagingError):
        store.read(token, 0)

    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"abc")
    link = store.root / "link_1"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        return
    with pytest.raises(StagingError):
        store.read("link_1", 3)


def _seed_batch(db: Database, *, status: str = "pending") -> None:
    db.create_attachment_batch("batch_1", OWNER, CID, NOW_ISO, status=status, now=NOW_ISO)
    db.add_attachment_item(
        "item_1",
        "batch_1",
        staging_token="token_1",
        display_name="a.txt",
        size_bytes=3,
        content_sha256="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        status="stored",
        now=NOW_ISO,
    )


def test_outbox_owns_attachment_batch_and_trigger_mirrors_delivery(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    _seed_batch(db)

    out_id = db.add_or_group_outbox(
        CID,
        CHAT,
        "hello",
        NOW_ISO,
        reengage=True,
        block_on_attachment_state=OWNER,
        attachment_batch_id="batch_1",
        telegram_message_id=10,
    )
    assert out_id > 0
    assert db.get_attachment_batch("batch_1", telegram_id=OWNER).status == "dispatching"
    row = db.get_outbox(out_id)
    assert row is not None and row.attachment_batch_id == "batch_1"

    assert db.set_outbox_status_if_in(out_id, "sent", NOW_ISO, {"pending"})
    assert db.get_attachment_batch("batch_1", telegram_id=OWNER).status == "delivered"


def test_send_prompt_appends_remote_paths_to_persisted_text(tmp_path) -> None:
    from types import SimpleNamespace

    from bot import handlers

    db = Database(str(tmp_path / "state.sqlite3"))
    _seed_batch(db)

    class Message:
        def __init__(self) -> None:
            self.replies = []

        async def reply_text(self, text, **kwargs):
            self.replies.append(text)
            return SimpleNamespace(message_id=1)

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=OWNER),
        effective_chat=SimpleNamespace(id=OWNER, type="private"),
        message=Message(),
    )
    context = SimpleNamespace(bot_data={"db": db}, bot=SimpleNamespace())

    assert asyncio.run(
        handlers._send_prompt(
            update,
            context,
            CID,
            "hello",
            attachment_batch_id="batch_1",
        )
    )
    item = db.list_outbox_by_status("pending")[0]
    assert "hello" in item.text
    assert f"/workspace/uploads/{CID}/batch_1/01-a.txt" in item.text


def test_caption_dispatch_ignores_already_processed_attachment_update(tmp_path) -> None:
    from types import SimpleNamespace

    from bot import handlers

    db = Database(str(tmp_path / "state.sqlite3"))
    _seed_batch(db)
    db.mark_update_processed(123, NOW_ISO)

    class Message:
        caption = "hello"
        message_id = 10

        def __init__(self) -> None:
            self.replies = []

        async def reply_text(self, text, **kwargs):
            self.replies.append(text)
            return SimpleNamespace(message_id=2)

    update = SimpleNamespace(
        update_id=123,
        effective_user=SimpleNamespace(id=OWNER),
        effective_chat=SimpleNamespace(id=OWNER, type="private"),
        message=Message(),
    )
    context = SimpleNamespace(bot_data={"db": db}, bot=SimpleNamespace())

    assert asyncio.run(
        handlers._send_prompt(
            update,
            context,
            CID,
            "hello",
            attachment_batch_id="batch_1",
        )
    )
    item = db.list_outbox_by_status("pending")[0]
    assert item.attachment_batch_id == "batch_1"


def test_accompanying_text_dispatches_batch_when_remote_delivery_enabled(tmp_path) -> None:
    from types import SimpleNamespace

    from bot import handlers

    db = Database(str(tmp_path / "state.sqlite3"))
    _seed_batch(db)
    db.set_last_accessed_conversation(OWNER, CID)

    class Message:
        text = "hello"
        message_id = 10

        def __init__(self) -> None:
            self.replies = []

        async def reply_text(self, text, **kwargs):
            self.replies.append(text)
            return SimpleNamespace(message_id=2)

    update = SimpleNamespace(
        update_id=123,
        effective_user=SimpleNamespace(id=OWNER),
        effective_chat=SimpleNamespace(id=OWNER, type="private"),
        message=Message(),
    )
    context = SimpleNamespace(
        bot_data={
            "db": db,
            "config": SimpleNamespace(attachment_remote_delivery_enabled=True),
        },
        bot=SimpleNamespace(),
    )

    assert asyncio.run(handlers._handle_accompanying_text(update, context)) is True
    item = db.list_outbox_by_status("pending")[0]
    assert item.attachment_batch_id == "batch_1"
    assert f"/workspace/uploads/{CID}/batch_1/01-a.txt" in item.text
    assert db.get_attachment_batch("batch_1", telegram_id=OWNER).status == "dispatching"


def test_outbox_rejects_attachment_batch_owned_by_another_user(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    _seed_batch(db)
    assert db.add_or_group_outbox(
        CID,
        CHAT,
        "hello",
        NOW_ISO,
        reengage=True,
        block_on_attachment_state=OWNER + 1,
        attachment_batch_id="batch_1",
    ) == 0
    assert db.get_attachment_batch("batch_1", telegram_id=OWNER).status == "pending"


def test_outbox_rejects_duplicate_attachment_batch(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    _seed_batch(db)
    first = db.add_or_group_outbox(
        CID,
        CHAT,
        "hello",
        NOW_ISO,
        reengage=True,
        block_on_attachment_state=OWNER,
        attachment_batch_id="batch_1",
    )
    assert first > 0
    assert db.add_or_group_outbox(
        CID,
        CHAT,
        "hello again",
        NOW_ISO,
        reengage=True,
        block_on_attachment_state=OWNER,
        attachment_batch_id="batch_1",
    ) == 0


class _FakeClient:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def get_conversations(self, ids):
        return [_conv()]

    async def send_message(self, conversation_id: str, text: str) -> None:
        self.sent.append((conversation_id, text))


class _FakeBot:
    def __init__(self) -> None:
        self.messages: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str) -> None:
        self.messages.append((chat_id, text))


def _post_claimed_item(tmp_path):
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.root.mkdir(parents=True)
    (store.root / "token_1").write_bytes(b"abc")
    _seed_batch(db)
    out_id = db.add_or_group_outbox(
        CID,
        CHAT,
        "hello",
        NOW_ISO,
        reengage=True,
        block_on_attachment_state=OWNER,
        attachment_batch_id="batch_1",
        telegram_message_id=10,
    )
    item = db.claim_outbox_by_id(out_id, NOW_ISO)
    assert item is not None
    return db, store, item


def test_post_claimed_uploads_then_sends_prompt_with_path(tmp_path, monkeypatch) -> None:
    from bot import outbox

    db, store, item = _post_claimed_item(tmp_path)
    uploaded: list[tuple[agent_files.AgentAccess, str, bytes]] = []

    async def fake_upload(access, remote_path, data, **kwargs):
        uploaded.append((access, remote_path, data))

    monkeypatch.setattr(agent_files, "upload_file", fake_upload)
    client = _FakeClient()
    asyncio.run(
        outbox._post_claimed(
            client,
            db,
            _FakeBot(),
            item,
            attachment_store=store,
            remote_delivery_enabled=True,
            attachment_host_allowlist=ALLOWED_HOSTS,
            attachment_host_resolver=_resolve,
        )
    )

    assert len(uploaded) == 1
    assert uploaded[0][1].endswith("/01-a.txt")
    assert uploaded[0][2] == b"abc"
    assert len(client.sent) == 1
    assert client.sent[0][1] == "hello"
    assert db.get_attachment_batch("batch_1", telegram_id=OWNER).status == "delivered"


def test_post_claimed_fails_closed_when_remote_delivery_is_disabled(tmp_path) -> None:
    from bot import outbox

    db, store, item = _post_claimed_item(tmp_path)
    client = _FakeClient()
    bot = _FakeBot()
    asyncio.run(
        outbox._post_claimed(
            client,
            db,
            bot,
            item,
            attachment_store=store,
            remote_delivery_enabled=False,
        )
    )
    assert client.sent == []
    assert bot.messages
    assert db.get_outbox(item.id).status == "failed"
    assert db.get_attachment_batch("batch_1", telegram_id=OWNER).status == "failed"


def test_post_claimed_permanent_upload_error_fails_batch(tmp_path, monkeypatch) -> None:
    from bot import outbox

    db, store, item = _post_claimed_item(tmp_path)

    async def fail_upload(access, remote_path, data, **kwargs):
        raise agent_files.AgentUploadError("bad endpoint", transient=False)

    monkeypatch.setattr(agent_files, "upload_file", fail_upload)
    client = _FakeClient()
    bot = _FakeBot()
    asyncio.run(
        outbox._post_claimed(
            client,
            db,
            bot,
            item,
            attachment_store=store,
            remote_delivery_enabled=True,
            attachment_host_allowlist=ALLOWED_HOSTS,
            attachment_host_resolver=_resolve,
        )
    )
    assert client.sent == []
    assert bot.messages
    assert db.get_outbox(item.id).status == "failed"
    assert db.get_attachment_batch("batch_1", telegram_id=OWNER).status == "failed"
