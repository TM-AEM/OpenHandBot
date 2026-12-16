"""OHB2-FILE-SENDING security hardening: F-01 through F-09 regression tests."""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import shutil
import socket
import ssl
import subprocess
import threading
from datetime import datetime, timezone

import httpcore
import httpx
import pytest

from bot import agent_files, attachments
from bot.attachments import StageStatus, StagingError, StagingStore
from bot.config import ConfigError, load_config
from bot.db import Database
from bot.errors import ApiError

OWNER = 4242
CHAT = OWNER
CID = "c" * 32
OTHER_CID = "d" * 32
NOW = datetime.now(timezone.utc)
NOW_ISO = NOW.isoformat()
ALLOWED_HOSTS = ("agent.example.com",)
PUBLIC = ("93.184.216.34",)


def _resolve(_host: str) -> tuple[str, ...]:
    return PUBLIC


def _conv(*, url: str = "https://agent.example.com", key: str | None = "s" * 32) -> dict:
    sandbox = {
        "id": "sandbox_1",
        "status": "RUNNING",
        "exposed_urls": [{"name": "AGENT_SERVER", "url": url}],
    }
    if key is not None:
        sandbox["session_api_key"] = key
    return {
        "id": CID,
        "sandbox_id": "sandbox_1",
        "sandbox_status": "RUNNING",
        "sandbox": sandbox,
    }


def _access(
    *,
    base_url: str = "https://agent.example.com",
    allowed_hosts: tuple[str, ...] = ALLOWED_HOSTS,
    resolved: tuple[str, ...] = PUBLIC,
) -> agent_files.AgentAccess:
    return agent_files.AgentAccess(
        base_url=base_url,
        session_api_key="k" * 32,
        sandbox_id="sandbox_1",
        allowed_hosts=allowed_hosts,
        resolved_addresses=resolved,
    )


# ------------------------------------------------------------------ F-01 allowlist
def test_discover_requires_non_empty_allowlist_and_resolver() -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(
            _conv(), CID, allowed_hosts=(), resolver=_resolve
        )
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(
            _conv(), CID, allowed_hosts=ALLOWED_HOSTS, resolver=None
        )


def test_allowlist_exact_and_suffix_semantics() -> None:
    assert agent_files.host_allowed("agent.example.com", ALLOWED_HOSTS)
    assert agent_files.host_allowed("a.example.com", (".example.com",))
    assert not agent_files.host_allowed("example.com", (".example.com",))
    assert not agent_files.host_allowed("evil-example.com", (".example.com",))
    assert agent_files.parse_host_allowlist(
        "Agent.Example.com, .Example.COM"
    ) == (".example.com", "agent.example.com")


@pytest.mark.parametrize(
    "entry",
    [
        "*.example.com",
        ".com",
        "https://example.com",
        "example.com:443",
        "127.0.0.1",
        ".127.0.0.1",
        "user@example.com",
        "",
    ],
)
def test_allowlist_rejects_unsafe_entries(entry) -> None:
    if entry == "":
        assert agent_files.parse_host_allowlist(entry) == ()
        return
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist(entry)


def test_allowlist_mismatch_fails_before_dns_or_request() -> None:
    conv = _conv(url="https://evil.example.com")
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(
            conv, CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve
        )


# -------------------------------------------------------------- F-02 SSRF / DNS
@pytest.mark.parametrize(
    "url",
    [
        "https://127.1",
        "https://10.1",
        "https://0177.0.0.1",
        "https://0x7f.0.0.1",
        "https://1.2.3.4.5",
        "https://[::1]",
        "https://[::ffff:10.0.0.1]",
        "https://localhost",
        "https://foo.localhost",
        "https://metadata.google.internal",
        "https://foo.local",
        "https://foo.home.arpa",
        "https://foo.123",
        "https://foo..com",
        "https://foo.com.",
        "https://foo_bar.com",
        "https://bücher.example.com",
    ],
)
def test_discover_rejects_internal_or_ambiguous_hosts(url) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(
            _conv(url=url), CID, allowed_hosts=("foo.com",), resolver=_resolve
        )


@pytest.mark.parametrize(
    "answer",
    [
        ("10.0.0.1",),
        ("127.0.0.1", "93.184.216.34"),
        (),
        ("not-an-ip",),
    ],
)
def test_discover_rejects_non_public_or_empty_dns_answers(answer) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(
            _conv(),
            CID,
            allowed_hosts=ALLOWED_HOSTS,
            resolver=lambda _host: answer,
        )


def test_discover_rejects_dns_resolver_failure() -> None:
    def boom(_host):
        raise OSError("dns down")

    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(
            _conv(), CID, allowed_hosts=ALLOWED_HOSTS, resolver=boom
        )


def test_upload_rechecks_allowlist_and_dns_before_request() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"file_size": 3})

    async def run(access, resolver):
        await agent_files._upload_file_with_test_transport(
            access,
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=httpx.MockTransport(handler),
            resolver=resolver,
        )

    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(
            run(_access(allowed_hosts=("evil.example.com",)), _resolve)
        )
    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(
            run(_access(), lambda _host: ("8.8.8.8",))
        )
    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(run(_access(resolved=()), _resolve))
    assert calls == 0


# ---------------------------------------------------------- F-03 credentials
def test_redirect_is_not_followed_and_key_is_not_forwarded() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            302, headers={"location": "https://evil.example.com/collect"}
        )

    async def run() -> None:
        await agent_files._upload_file_with_test_transport(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=httpx.MockTransport(handler),
            resolver=_resolve,
        )

    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(run())
    assert len(requests) == 1
    assert requests[0].url.host == "agent.example.com"
    assert "authorization" not in requests[0].headers
    assert requests[0].headers["X-Session-API-Key"] == "k" * 32


def test_upload_error_does_not_echo_key_or_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    async def run() -> None:
        await agent_files._upload_file_with_test_transport(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=httpx.MockTransport(handler),
            resolver=_resolve,
        )

    with pytest.raises(agent_files.AgentUploadError) as exc_info:
        asyncio.run(run())
    text = str(exc_info.value)
    assert "k" * 32 not in text
    assert "agent.example.com" not in text
    assert exc_info.value.transient is True


# ------------------------------------------------------- F-04 staging integrity
def test_staging_read_rejects_same_size_replacement(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.root.mkdir(parents=True)
    token = "token_1"
    (store.root / token).write_bytes(b"abc")
    digest = hashlib.sha256(b"abc").hexdigest()

    assert store.read(token, 3, expected_sha256=digest) == b"abc"
    (store.root / token).write_bytes(b"abd")
    with pytest.raises(StagingError):
        store.read(token, 3, expected_sha256=digest)
    with pytest.raises(StagingError):
        store.read(token, 3, expected_sha256="not-a-hash")


def test_staging_store_records_hash(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.ensure_root()
    db.create_attachment_batch("b1", OWNER, CID, NOW_ISO, now=NOW_ISO)
    db.add_attachment_item("i1", "b1", now=NOW_ISO)
    result = store.store(
        telegram_id=OWNER,
        batch_id="b1",
        item_id="i1",
        chunks=[b"abc"],
        row_created=True,
    )
    assert result.stored
    item = db.list_attachment_items("b1")[0]
    assert item.content_sha256 == hashlib.sha256(b"abc").hexdigest()
    assert store.read(item.staging_token, item.size_bytes, expected_sha256=item.content_sha256) == b"abc"


# ------------------------------------------------------------- F-05 isolation
def test_outbox_rejects_batch_from_another_conversation(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    db.create_attachment_batch("b1", OWNER, OTHER_CID, NOW_ISO, now=NOW_ISO)
    db.add_attachment_item(
        "i1", "b1", staging_token="token_1", size_bytes=3,
        content_sha256=hashlib.sha256(b"abc").hexdigest(), status="stored",
        now=NOW_ISO,
    )
    assert db.add_or_group_outbox(
        CID,
        CHAT,
        "hello",
        NOW_ISO,
        reengage=True,
        block_on_attachment_state=OWNER,
        attachment_batch_id="b1",
    ) == 0


# --------------------------------------------------------- F-06/F-07 lifecycle
def _seed_remote(tmp_path, *, count: int = 1, hash_value: str | None = None):
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.root.mkdir(parents=True)
    db.create_attachment_batch("b1", OWNER, CID, NOW_ISO, now=NOW_ISO)
    for index in range(1, count + 1):
        data = f"file-{index}".encode()
        token = f"token_{index}"
        (store.root / token).write_bytes(data)
        db.add_attachment_item(
            f"i{index}",
            "b1",
            staging_token=token,
            display_name=f"{index}.txt",
            size_bytes=len(data),
            content_sha256=hash_value or hashlib.sha256(data).hexdigest(),
            status="stored",
            now=NOW_ISO,
        )
    out_id = db.add_or_group_outbox(
        CID,
        CHAT,
        "hello",
        NOW_ISO,
        reengage=True,
        block_on_attachment_state=OWNER,
        attachment_batch_id="b1",
        telegram_message_id=10,
    )
    item = db.claim_outbox_by_id(out_id, NOW_ISO)
    assert item is not None
    return db, store, item


class _Client:
    def __init__(self, *, convs: list[dict] | None = None, send_error=None) -> None:
        self._convs = convs or [_conv()]
        self._send_error = send_error
        self.sent: list[tuple[str, str]] = []

    async def get_conversations(self, _ids):
        if len(self._convs) > 1:
            return [self._convs.pop(0)]
        return [self._convs[0]]

    async def send_message(self, conversation_id: str, text: str) -> None:
        if self._send_error is not None:
            raise self._send_error
        self.sent.append((conversation_id, text))


class _Bot:
    def __init__(self) -> None:
        self.messages: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str) -> None:
        self.messages.append((chat_id, text))


def _post(db, store, item, client=None, **kwargs):
    from bot import outbox

    return outbox._post_claimed(
        client or _Client(),
        db,
        _Bot(),
        item,
        attachment_store=store,
        remote_delivery_enabled=True,
        attachment_host_allowlist=ALLOWED_HOSTS,
        attachment_host_resolver=_resolve,
        **kwargs,
    )


@pytest.mark.parametrize(
    ("status", "batch_status"),
    [
        ("sent", "delivered"),
        ("unknown", "uncertain"),
        ("failed", "failed"),
        ("discarded", "failed"),
    ],
)
def test_outbox_trigger_mirrors_terminal_states(tmp_path, status, batch_status) -> None:
    db, _store, item = _seed_remote(tmp_path)
    assert db.set_outbox_status_if_in(item.id, status, NOW_ISO, {"claimed"})
    assert db.get_attachment_batch("b1", telegram_id=OWNER).status == batch_status


def test_chat_deleted_during_upload_is_not_sent(tmp_path, monkeypatch) -> None:
    db, store, item = _seed_remote(tmp_path)

    async def delete_during_upload(access, remote_path, data, **kwargs):
        db._tombstone_nocommit(CID, NOW_ISO)
        db._conn.commit()

    monkeypatch.setattr(agent_files, "upload_file", delete_during_upload)
    client = _Client()
    asyncio.run(_post(db, store, item, client))

    assert client.sent == []
    assert db.get_outbox(item.id).status == "discarded"
    assert db.get_attachment_batch("b1", telegram_id=OWNER).status == "failed"


def test_partial_upload_transient_error_retries_without_prompt(tmp_path, monkeypatch) -> None:
    db, store, item = _seed_remote(tmp_path, count=2)
    calls = 0

    async def flaky(access, remote_path, data, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise agent_files.AgentUploadError("temporary", transient=True)

    monkeypatch.setattr(agent_files, "upload_file", flaky)
    client = _Client()
    asyncio.run(_post(db, store, item, client))

    assert calls == 2
    assert client.sent == []
    assert db.get_outbox(item.id).status == "pending"
    assert db.get_attachment_batch("b1", telegram_id=OWNER).status == "dispatching"


def test_uncertain_send_after_upload_is_not_retried(tmp_path, monkeypatch) -> None:
    db, store, item = _seed_remote(tmp_path)

    async def upload(access, remote_path, data, **kwargs):
        return None

    monkeypatch.setattr(agent_files, "upload_file", upload)
    client = _Client(send_error=ApiError("timeout"))
    asyncio.run(_post(db, store, item, client))

    assert db.get_outbox(item.id).status == "unknown"
    assert db.get_attachment_batch("b1", telegram_id=OWNER).status == "uncertain"


def test_missing_hash_fails_closed_without_upload(tmp_path, monkeypatch) -> None:
    db, store, item = _seed_remote(tmp_path, hash_value="not-a-hash")
    calls = 0

    async def upload(access, remote_path, data, **kwargs):
        nonlocal calls
        calls += 1

    monkeypatch.setattr(agent_files, "upload_file", upload)
    client = _Client()
    asyncio.run(_post(db, store, item, client))

    assert calls == 0
    assert client.sent == []
    assert db.get_outbox(item.id).status == "failed"


def test_missing_allowlist_fails_closed_without_upload(tmp_path, monkeypatch) -> None:
    db, store, item = _seed_remote(tmp_path)
    calls = 0

    async def upload(access, remote_path, data, **kwargs):
        nonlocal calls
        calls += 1

    monkeypatch.setattr(agent_files, "upload_file", upload)
    from bot import outbox

    asyncio.run(
        outbox._post_claimed(
            _Client(),
            db,
            _Bot(),
            item,
            attachment_store=store,
            remote_delivery_enabled=True,
            attachment_host_allowlist=(),
            attachment_host_resolver=_resolve,
        )
    )
    assert calls == 0
    assert db.get_outbox(item.id).status == "failed"


def test_session_key_unavailable_on_later_read_fails_closed(tmp_path, monkeypatch) -> None:
    db, store, item = _seed_remote(tmp_path)
    calls = 0

    async def upload(access, remote_path, data, **kwargs):
        nonlocal calls
        calls += 1

    monkeypatch.setattr(agent_files, "upload_file", upload)
    client = _Client(convs=[_conv(), _conv(key=None)])
    asyncio.run(_post(db, store, item, client))

    assert calls == 0
    assert client.sent == []
    assert db.get_outbox(item.id).status == "failed"


# ------------------------------------------------------------------- F-09 config
def _env(**overrides) -> dict:
    values = {
        "TELEGRAM_BOT_TOKEN": "123456:ABCdef-ghiJKL_mnoPQR",
        "OPENHANDS_API_KEY": "sk-oh-test-key-123456",
        "ALLOWED_TELEGRAM_ID": "123",
    }
    values.update(overrides)
    return values


def test_config_requires_allowlist_when_remote_delivery_is_enabled() -> None:
    with pytest.raises(ConfigError):
        load_config(_env(ATTACHMENT_REMOTE_DELIVERY_ENABLED="1"))


def test_config_parses_and_normalizes_allowlist() -> None:
    cfg = load_config(
        _env(
            ATTACHMENT_REMOTE_DELIVERY_ENABLED="1",
            AGENT_SERVER_HOST_ALLOWLIST="Agent.Example.com, .Example.ORG",
        )
    )
    assert cfg.agent_server_host_allowlist == (".example.org", "agent.example.com")


def test_config_rejects_invalid_allowlist() -> None:
    with pytest.raises(ConfigError):
        load_config(_env(AGENT_SERVER_HOST_ALLOWLIST="*.example.com"))


# ------------------------------------------------ targeted error-path coverage
def test_host_and_allowlist_parser_edge_cases() -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.host_allowed(123, ALLOWED_HOSTS)
    assert agent_files.parse_host_allowlist(None) == ()
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist(123)
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist(["agent.example.com", 1])
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist(".")
    assert agent_files.validate_agent_base_url("https://8.8.8.8") == "https://8.8.8.8"


def test_default_resolver_deduplicates_addresses(monkeypatch) -> None:
    def fake_getaddrinfo(*_args, **_kwargs):
        return [
            (2, 1, 6, "", ("93.184.216.34", 0)),
            (2, 1, 6, "", ("93.184.216.34", 0)),
        ]

    monkeypatch.setattr(agent_files.socket, "getaddrinfo", fake_getaddrinfo)
    assert agent_files.resolve_host_addresses("agent.example.com") == ("93.184.216.34",)


@pytest.mark.parametrize(
    "answer",
    ["93.184.216.34", [1], ["not-an-ip"], ["10.0.0.1"], []],
)
def test_resolve_public_addresses_rejects_bad_answers(answer) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.resolve_public_addresses("agent.example.com", lambda _host: answer)


@pytest.mark.parametrize(
    ("raw", "kwargs"),
    [
        (123, {}),
        ("", {}),
        ("https://agent.example.com\\x", {}),
        ("https://agent.example.com/%2f", {}),
        ("https://agent.example.com//x", {}),
        ("https://agent.example.com/a/../b", {}),
        ("https://agent.example.com", {"resolved_addresses": "93.184.216.34"}),
        ("https://agent.example.com", {"resolved_addresses": [1]}),
        ("https://agent.example.com", {"resolved_addresses": ["not-an-ip"]}),
        ("https://agent.example.com", {"resolved_addresses": ["10.0.0.1"]}),
        ("https://agent.example.com", {"resolved_addresses": []}),
    ],
)
def test_validate_base_url_rejects_bad_values(raw, kwargs) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.validate_agent_base_url(raw, **kwargs)


def test_validate_base_url_normalizes_a_safe_path() -> None:
    assert (
        agent_files.validate_agent_base_url("https://agent.example.com/foo/")
        == "https://agent.example.com/foo"
    )


def test_discover_rejects_non_mapping_and_bad_sandbox_id() -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access([], CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)
    conv = _conv()
    conv["sandbox"]["id"] = 123
    conv["sandbox_id"] = 123
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(conv, CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)


def test_discover_rejects_invalid_conversation_url_fallback() -> None:
    conv = {"id": CID, "sandbox": {"session_api_key": "s" * 32, "exposed_urls": []}}
    conv["conversation_url"] = "not-a-conversation-url"
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.discover_agent_access(conv, CID, allowed_hosts=ALLOWED_HOSTS, resolver=_resolve)


@pytest.mark.parametrize(
    ("conversation_id", "batch_id", "index"),
    [("bad/id", "b1", 1), (CID, "bad/id", 1), (CID, "b1", 0), (CID, "b1", True)],
)
def test_build_remote_path_rejects_unsafe_components(conversation_id, batch_id, index) -> None:
    with pytest.raises(agent_files.AgentUploadError):
        agent_files.build_remote_path(conversation_id, batch_id, index, "a.txt")


def test_upload_rejects_invalid_path_and_missing_allowlist() -> None:
    async def run(access, remote_path):
        await agent_files.upload_file(access, remote_path, b"abc", resolver=_resolve)

    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(run(_access(), "bad-path"))
    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(run(_access(allowed_hosts=()), "/workspace/uploads/c/b/01-a.txt"))


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: (_ for _ in ()).throw(httpx.HTTPError("protocol")),
        lambda request: (_ for _ in ()).throw(RuntimeError("unexpected")),
    ],
)
def test_upload_maps_other_transport_errors(handler) -> None:
    async def run() -> None:
        await agent_files._upload_file_with_test_transport(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=httpx.MockTransport(handler),
            resolver=_resolve,
        )

    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(run())


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(418),
        httpx.Response(200, content=b"not-json"),
        httpx.Response(200, json=[1]),
    ],
)
def test_upload_rejects_unexpected_success_shapes(response) -> None:
    async def run() -> None:
        await agent_files._upload_file_with_test_transport(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=httpx.MockTransport(lambda _request: response),
            resolver=_resolve,
        )

    with pytest.raises(agent_files.AgentUploadError):
        asyncio.run(run())


# ------------------------------------------------------- remediation regressions
@pytest.mark.parametrize(
    "answer",
    [
        "64:ff9b::7f00:1",       # NAT64 -> 127.0.0.1
        "64:ff9b::a00:1",        # NAT64 -> 10.0.0.1
        "64:ff9b:1::7f00:1",     # local-use NAT64 -> loopback
        "64:ff9b:1::5db8:d822",  # local-use NAT64 -> public IPv4
        "224.0.0.1",             # IPv4 multicast
        "239.255.255.250",       # IPv4 multicast
        "ff02::1",               # IPv6 link-local multicast
        "ff05::1",               # IPv6 site-local multicast
        "::ffff:224.0.0.1",      # IPv4-mapped multicast
        "64:ff9b::e000:1",       # well-known NAT64 -> multicast 224.0.0.1
        "5f00::1",               # reserved IPv6
        "2001:db8::1",           # documentation
        "::1",
        "fc00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.1",
        "192.0.2.1",
        "198.51.100.1",
        "203.0.113.1",
        "240.0.0.1",
        "255.255.255.255",
        "100.64.0.1",
        "169.254.169.254",
    ],
)
def test_nat64_reserved_and_internal_answers_are_rejected(answer: str) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.resolve_public_addresses(
            "agent.example.com", lambda _host: (answer,)
        )
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.validate_agent_base_url(
            "https://agent.example.com", resolved_addresses=(answer,)
        )


@pytest.mark.parametrize(
    "answer",
    [
        "93.184.216.34",
        "2001:4860:4860::8888",
        "64:ff9b::5db8:d822",    # well-known NAT64 -> public 93.184.216.34
    ],
)
def test_public_ipv4_ipv6_and_public_nat64_are_accepted(answer: str) -> None:
    assert agent_files.resolve_public_addresses(
        "agent.example.com", lambda _host: (answer,)
    ) == (answer,)


@pytest.mark.parametrize(
    "raw",
    [
        "https://127.1",
        "https://0177.0.0.1",
        "https://0x7f000001",
        "https://0x7f.0.0.1",
        "https://1.2.3.4.5",
        "https://foo.123",
    ],
)
def test_numeric_host_forms_are_rejected_directly(raw: str) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.validate_agent_base_url(raw)


@pytest.mark.parametrize(
    "raw",
    ["https://224.0.0.1", "https://239.255.255.250"],
)
def test_multicast_ip_literal_rejected_by_url_validation(raw: str) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.validate_agent_base_url(raw)


@pytest.mark.parametrize(
    "entry",
    ["127.1", "0177.0.0.1", "0x7f000001", "1.2.3.4.5", "foo.123"],
)
def test_parse_allowlist_rejects_ambiguous_numeric_entries(entry: str) -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist(entry)


def test_public_suffix_allowlist_entries_are_rejected() -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist(".co.uk")
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist("co.uk")
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist(".github.io")
    assert agent_files.parse_host_allowlist(".example.co.uk") == (".example.co.uk",)
    assert agent_files.parse_host_allowlist("example.co.uk") == ("example.co.uk",)
    assert agent_files.parse_host_allowlist(".example.com") == (".example.com",)


def test_ipv6_literal_policy_is_consistent() -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.validate_agent_base_url("https://[2001:4860:4860::8888]")
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.parse_host_allowlist("[2001:4860:4860::8888]")
    # IPv6 DNS answers remain supported; only IPv6 literals are rejected.
    assert agent_files.resolve_public_addresses(
        "agent.example.com", lambda _host: ("2001:4860:4860::8888",)
    ) == ("2001:4860:4860::8888",)


def test_agent_access_repr_hides_session_key() -> None:
    rendered = repr(_access())
    assert "k" * 32 not in rendered
    assert "session_api_key" not in rendered


def test_upload_client_uses_verified_tls_and_ignores_proxy_environment(
    monkeypatch,
) -> None:
    seen: list[dict] = []

    class _FakeClient:
        def __init__(self, **kwargs):
            seen.append(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, *_args, **_kwargs):
            return httpx.Response(200, json={"file_size": 3})

    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setattr(agent_files.httpx, "AsyncClient", _FakeClient)

    async def run() -> None:
        await agent_files.upload_file(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            resolver=_resolve,
        )

    asyncio.run(run())
    assert seen
    assert seen[-1]["verify"] is True
    assert seen[-1]["trust_env"] is False
    assert seen[-1]["follow_redirects"] is False


def test_upload_rechecks_dns_off_event_loop_thread() -> None:
    loop_threads: list[int] = []
    resolver_threads: list[int] = []

    def resolver(_host: str) -> tuple[str, ...]:
        resolver_threads.append(threading.get_ident())
        return PUBLIC

    async def run() -> None:
        loop_threads.append(threading.get_ident())
        await agent_files._upload_file_with_test_transport(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(200, json={"file_size": 3})
            ),
            resolver=resolver,
        )

    asyncio.run(run())
    assert loop_threads and resolver_threads
    assert resolver_threads[0] != loop_threads[0]


def test_write_to_path_hashes_from_the_same_write(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.root.mkdir(parents=True)
    path = store.root / "token"
    written = store._write_to_path(path, [b"ab", b"c"], 10)
    assert int(written) == 3
    assert written.head == b"abc"
    assert written.digest == hashlib.sha256(b"abc").hexdigest()
    assert path.read_bytes() == b"abc"


def test_store_does_not_reopen_path_for_hash(tmp_path, monkeypatch) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.root.mkdir(parents=True)
    db.create_attachment_batch("b1", OWNER, CID, NOW_ISO, now=NOW_ISO)

    def boom(_path):
        raise AssertionError("path-based hash must not be used in production")

    monkeypatch.setattr(attachments, "_sha256_path", boom)
    result = store.store(
        telegram_id=OWNER,
        batch_id="b1",
        item_id="i1",
        display_name="a.txt",
        chunks=[b"abc"],
    )
    assert result.status is StageStatus.STORED
    item = db.get_attachment_item("i1")
    assert item is not None
    assert item.content_sha256 == hashlib.sha256(b"abc").hexdigest()


def test_staging_helpers_do_not_follow_symlinks(tmp_path) -> None:
    db = Database(str(tmp_path / "state.sqlite3"))
    store = StagingStore(db, str(tmp_path / "state.sqlite3"))
    store.root.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.write_bytes(b"secret")
    link = store.root / "link"
    link.symlink_to(outside)

    with pytest.raises(OSError):
        attachments._read_head(link)
    with pytest.raises(OSError):
        attachments._sha256_path(link)


class _FakeNetworkStream(httpcore.AsyncNetworkStream):
    def __init__(
        self,
        *,
        status: int = 200,
        body: bytes = b'{"file_size": 3}',
        mode: str = "ok",
    ) -> None:
        self.status = status
        self.body = body
        self.mode = mode
        self.request = bytearray()
        self.server_hostname: str | None = None
        self.tls_context: ssl.SSLContext | None = None
        self.closed = 0
        self._response_sent = False

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> "_FakeNetworkStream":
        self.tls_context = ssl_context
        self.server_hostname = server_hostname
        return self

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self.request.extend(buffer)

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        if self.mode == "timeout":
            await asyncio.sleep(timeout if timeout is not None else 3600)
            raise httpcore.ReadTimeout("simulated read timeout")
        if self.mode == "read_error":
            raise httpcore.ReadError("simulated read error")
        if self._response_sent:
            return b""
        self._response_sent = True
        reason = b"OK" if self.status == 200 else b"Found"
        return (
            b"HTTP/1.1 "
            + str(self.status).encode()
            + b" "
            + reason
            + b"\r\nContent-Type: application/json\r\nContent-Length: "
            + str(len(self.body)).encode()
            + b"\r\n\r\n"
            + self.body
        )

    async def aclose(self) -> None:
        self.closed += 1


class _RecordingNetworkBackend(httpcore.AsyncNetworkBackend):
    def __init__(
        self,
        *,
        fail_addresses: set[str] | None = None,
        status: int = 200,
        mode: str = "ok",
    ) -> None:
        self.fail_addresses = fail_addresses or set()
        self.status = status
        self.mode = mode
        self.connected: list[tuple[str, int]] = []
        self.streams: list[_FakeNetworkStream] = []

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options=None,
    ) -> httpcore.AsyncNetworkStream:
        self.connected.append((host, port))
        if host in self.fail_addresses:
            raise httpcore.ConnectError("simulated connection failure")
        stream = _FakeNetworkStream(status=self.status, mode=self.mode)
        self.streams.append(stream)
        return stream

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options=None,
    ) -> httpcore.AsyncNetworkStream:
        raise httpcore.ConnectError("unix sockets are not used")

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(0)


def _run_upload_with_transport(transport, resolver=_resolve) -> None:
    async def run() -> None:
        await agent_files._upload_file_with_test_transport(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=transport,
            resolver=resolver,
        )

    asyncio.run(run())


def _install_recording_pinned_transport(monkeypatch, backend: _RecordingNetworkBackend):
    real_transport = agent_files.PinnedAsyncHTTPTransport

    class _RecordingTransport(real_transport):
        instances: list["_RecordingTransport"] = []

        def __init__(self, addresses, *, expected_host=None, **_kwargs):
            super().__init__(
                addresses,
                expected_host=expected_host,
                network_backend=backend,
            )
            self.closed = 0
            type(self).instances.append(self)

        async def __aexit__(self, *args) -> None:
            self.closed += 1
            await super().__aexit__(*args)

        async def aclose(self) -> None:
            self.closed += 1
            await super().aclose()

    monkeypatch.setattr(agent_files, "PinnedAsyncHTTPTransport", _RecordingTransport)
    return _RecordingTransport


def _run_public_upload() -> None:
    async def run() -> None:
        await agent_files.upload_file(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            resolver=_resolve,
        )

    asyncio.run(run())


def test_public_upload_file_has_no_transport_override() -> None:
    assert "transport" not in inspect.signature(agent_files.upload_file).parameters
    assert "_upload_file_with_test_transport" not in agent_files.__all__

    with pytest.raises(TypeError):
        agent_files.upload_file(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(200, json={"file_size": 3})
            ),
        )


def test_public_upload_closes_pinned_transport_on_success(monkeypatch) -> None:
    backend = _RecordingNetworkBackend()
    transport_type = _install_recording_pinned_transport(monkeypatch, backend)
    _run_public_upload()
    assert backend.streams and backend.streams[0].closed == 1
    assert transport_type.instances and transport_type.instances[0].closed == 1


def test_public_upload_closes_pinned_transport_when_client_construction_fails(
    monkeypatch,
) -> None:
    backend = _RecordingNetworkBackend()
    transport_type = _install_recording_pinned_transport(monkeypatch, backend)

    class _FailingClient:
        def __init__(self, *_args, **_kwargs):
            raise RuntimeError("client construction failed")

    monkeypatch.setattr(agent_files.httpx, "AsyncClient", _FailingClient)
    with pytest.raises(agent_files.AgentUploadError) as exc_info:
        _run_public_upload()

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "client construction failed"
    assert exc_info.value.transient is False
    assert transport_type.instances and transport_type.instances[0].closed == 1
    assert backend.connected == []
    assert backend.streams == []


def test_public_upload_preserves_client_error_when_transport_close_fails(
    monkeypatch,
) -> None:
    backend = _RecordingNetworkBackend()
    transport_type = _install_recording_pinned_transport(monkeypatch, backend)

    async def _failing_close(self) -> None:
        self.closed += 1
        raise RuntimeError("transport close failed")

    monkeypatch.setattr(transport_type, "aclose", _failing_close)

    class _FailingClient:
        def __init__(self, *_args, **_kwargs):
            raise RuntimeError("client construction failed")

    monkeypatch.setattr(agent_files.httpx, "AsyncClient", _FailingClient)
    with pytest.raises(agent_files.AgentUploadError) as exc_info:
        _run_public_upload()

    assert isinstance(exc_info.value.__cause__, RuntimeError)
    assert str(exc_info.value.__cause__) == "client construction failed"
    assert transport_type.instances and transport_type.instances[0].closed == 1
    assert backend.connected == []


def test_public_upload_closes_pinned_transport_on_http_error(monkeypatch) -> None:
    backend = _RecordingNetworkBackend(status=500)
    _install_recording_pinned_transport(monkeypatch, backend)
    with pytest.raises(agent_files.AgentUploadError):
        _run_public_upload()
    assert backend.streams and backend.streams[0].closed == 1


def test_public_upload_closes_pinned_transport_on_read_error(monkeypatch) -> None:
    backend = _RecordingNetworkBackend(mode="read_error")
    _install_recording_pinned_transport(monkeypatch, backend)
    with pytest.raises(agent_files.AgentUploadError):
        _run_public_upload()
    assert backend.streams and backend.streams[0].closed == 1


def test_public_upload_closes_pinned_transport_on_connection_error(monkeypatch) -> None:
    backend = _RecordingNetworkBackend(fail_addresses={PUBLIC[0]})
    transport_type = _install_recording_pinned_transport(monkeypatch, backend)
    with pytest.raises(agent_files.AgentUploadError):
        _run_public_upload()
    assert transport_type.instances and transport_type.instances[0].closed == 1


def test_public_upload_closes_pinned_transport_on_timeout(monkeypatch) -> None:
    backend = _RecordingNetworkBackend(mode="timeout")
    _install_recording_pinned_transport(monkeypatch, backend)
    monkeypatch.setattr(agent_files, "UPLOAD_TIMEOUT_SECONDS", 0.05)
    with pytest.raises(agent_files.AgentUploadError):
        _run_public_upload()
    assert backend.streams and backend.streams[0].closed == 1


def test_public_upload_closes_pinned_transport_on_cancellation(monkeypatch) -> None:
    backend = _RecordingNetworkBackend(mode="timeout")
    _install_recording_pinned_transport(monkeypatch, backend)

    async def run() -> None:
        task = asyncio.create_task(
            agent_files.upload_file(
                _access(),
                "/workspace/uploads/c/b/01-a.txt",
                b"abc",
                resolver=_resolve,
            )
        )
        while not backend.streams:
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert backend.streams and backend.streams[0].closed == 1


def _remove_tls_files(cert, key) -> None:
    cert.unlink(missing_ok=True)
    key.unlink(missing_ok=True)


def test_tls_material_cleanup_is_scoped_to_test_tmp(tmp_path) -> None:
    cert = tmp_path / "cert.pem"
    key = tmp_path / "key.pem"
    keep = tmp_path / "keep.txt"
    cert.write_text("cert", encoding="ascii")
    key.write_text("key", encoding="ascii")
    keep.write_text("keep", encoding="ascii")

    _remove_tls_files(cert, key)

    assert not cert.exists()
    assert not key.exists()
    assert keep.exists()


def test_real_local_tls_pinned_transport_peer_sni_host_and_certificate(
    tmp_path, monkeypatch, request
) -> None:
    cert = tmp_path / "cert.pem"
    key = tmp_path / "key.pem"
    request.addfinalizer(lambda: _remove_tls_files(cert, key))
    if shutil.which("openssl") is None:
        pytest.skip("openssl is required for the local TLS probe")
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "1",
            "-subj",
            "/CN=agent.example.com",
            "-addext",
            "subjectAltName=DNS:agent.example.com",
        ],
        check=True,
        capture_output=True,
    )

    observed: dict[str, object] = {}
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert, key)

    def record_sni(_ssl_object, server_name, _context):
        observed.setdefault("snis", []).append(server_name)

    server_context.set_servername_callback(record_sni)

    async def handle(reader, writer) -> None:
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            headers = {}
            for line in head.split(b"\r\n")[1:]:
                if b":" in line:
                    name, value = line.split(b":", 1)
                    headers[name.strip().lower()] = value.strip()
            length = int(headers.get(b"content-length", b"0"))
            if length:
                await reader.readexactly(length)
            observed["peer"] = writer.get_extra_info("peername")
            observed["host"] = headers.get(b"host", b"").decode("ascii")
            body = b'{"ok":true}'
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                b"Content-Length: "
                + str(len(body)).encode()
                + b"\r\nConnection: close\r\n\r\n"
                + body
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    original_policy = agent_files._is_public_address
    monkeypatch.setattr(
        agent_files,
        "_is_public_address",
        lambda address: True if address.is_loopback else original_policy(address),
    )
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    client_context = ssl.create_default_context(cafile=str(cert))

    async def run() -> None:
        server = await asyncio.start_server(handle, "127.0.0.1", 0, ssl=server_context)
        port = server.sockets[0].getsockname()[1]
        try:
            transport = agent_files.PinnedAsyncHTTPTransport(
                ("127.0.0.1",),
                expected_host="agent.example.com",
                verify=client_context,
            )
            async with httpx.AsyncClient(
                transport=transport,
                trust_env=False,
                timeout=5,
            ) as client:
                response = await client.post(
                    f"https://agent.example.com:{port}/probe",
                    content=b"abc",
                )
            assert response.status_code == 200

            wrong_transport = agent_files.PinnedAsyncHTTPTransport(
                ("127.0.0.1",),
                expected_host="wrong.example.com",
                verify=client_context,
            )
            async with httpx.AsyncClient(
                transport=wrong_transport,
                trust_env=False,
                timeout=5,
            ) as client:
                with pytest.raises(httpx.ConnectError):
                    await client.post(
                        f"https://wrong.example.com:{port}/probe",
                        content=b"abc",
                    )
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(run())
    assert observed["peer"][0] == "127.0.0.1"
    assert observed["snis"][0] == "agent.example.com"
    assert observed["snis"][-1] == "wrong.example.com"
    assert str(observed["host"]).startswith("agent.example.com:")


def test_upload_file_defaults_to_pinned_transport(monkeypatch) -> None:
    backend = _RecordingNetworkBackend()
    seen: list[tuple[tuple[str, ...], str | None]] = []
    real_transport = agent_files.PinnedAsyncHTTPTransport

    class _RecordingTransport(real_transport):
        def __init__(self, addresses, *, expected_host=None, **_kwargs):
            seen.append((tuple(addresses), expected_host))
            super().__init__(
                addresses,
                expected_host=expected_host,
                network_backend=backend,
            )

    monkeypatch.setattr(agent_files, "PinnedAsyncHTTPTransport", _RecordingTransport)

    async def run() -> None:
        await agent_files.upload_file(
            _access(),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            resolver=_resolve,
        )

    asyncio.run(run())
    assert seen == [(PUBLIC, "agent.example.com")]
    assert backend.connected == [("93.184.216.34", 443)]


def test_upload_creates_a_fresh_pinned_transport_per_call(monkeypatch) -> None:
    seen: list[tuple[str, ...]] = []
    real_transport = agent_files.PinnedAsyncHTTPTransport

    class _RecordingTransport(real_transport):
        def __init__(self, addresses, *, expected_host=None, **_kwargs):
            seen.append(tuple(addresses))
            super().__init__(
                addresses,
                expected_host=expected_host,
                network_backend=_RecordingNetworkBackend(),
            )

    monkeypatch.setattr(agent_files, "PinnedAsyncHTTPTransport", _RecordingTransport)

    async def run() -> None:
        await agent_files.upload_file(
            _access(resolved=("93.184.216.34",)),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            resolver=lambda _host: ("93.184.216.34",),
        )
        await agent_files.upload_file(
            _access(resolved=("1.1.1.1",)),
            "/workspace/uploads/c/b/01-a.txt",
            b"abc",
            resolver=lambda _host: ("1.1.1.1",),
        )

    asyncio.run(run())
    assert seen == [("93.184.216.34",), ("1.1.1.1",)]


def test_pinned_transport_uses_validated_ip_and_original_tls_identity(monkeypatch) -> None:
    backend = _RecordingNetworkBackend()
    calls: list[str] = []

    def resolver(host: str) -> tuple[str, ...]:
        calls.append(host)
        return PUBLIC

    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    transport = agent_files.PinnedAsyncHTTPTransport(
        PUBLIC,
        expected_host="agent.example.com",
        network_backend=backend,
    )
    _run_upload_with_transport(transport, resolver)

    assert calls == ["agent.example.com"]
    assert backend.connected == [("93.184.216.34", 443)]
    stream = backend.streams[0]
    assert stream.server_hostname == "agent.example.com"
    assert stream.tls_context is not None
    assert stream.tls_context.check_hostname is True
    assert stream.tls_context.verify_mode == ssl.CERT_REQUIRED
    request = bytes(stream.request).lower()
    assert b"host: agent.example.com" in request
    assert b"x-session-api-key: " + (b"k" * 32) in request


def test_pinned_transport_does_not_resolve_again_after_validation(monkeypatch) -> None:
    backend = _RecordingNetworkBackend()
    calls: list[str] = []

    def resolver(host: str) -> tuple[str, ...]:
        calls.append(host)
        # Any second lookup would be the rebinding window; it must never happen.
        return PUBLIC if len(calls) == 1 else ("127.0.0.1",)

    def fail_getaddrinfo(*_args, **_kwargs):
        raise AssertionError("transport performed an uncontrolled DNS lookup")

    monkeypatch.setattr(socket, "getaddrinfo", fail_getaddrinfo)
    transport = agent_files.PinnedAsyncHTTPTransport(
        PUBLIC,
        expected_host="agent.example.com",
        network_backend=backend,
    )
    _run_upload_with_transport(transport, resolver)

    assert calls == ["agent.example.com"]
    assert backend.connected == [("93.184.216.34", 443)]


def test_pinned_transport_retries_only_validated_addresses() -> None:
    backend = _RecordingNetworkBackend(fail_addresses={"93.184.216.34"})
    transport = agent_files.PinnedAsyncHTTPTransport(
        ("93.184.216.34", "1.1.1.1"),
        expected_host="agent.example.com",
        network_backend=backend,
    )
    _run_upload_with_transport(transport)

    assert backend.connected == [
        ("93.184.216.34", 443),
        ("1.1.1.1", 443),
    ]


def test_pinned_transport_fails_closed_when_all_addresses_fail() -> None:
    backend = _RecordingNetworkBackend(
        fail_addresses={"93.184.216.34", "1.1.1.1"}
    )
    transport = agent_files.PinnedAsyncHTTPTransport(
        ("93.184.216.34", "1.1.1.1"),
        expected_host="agent.example.com",
        network_backend=backend,
    )
    with pytest.raises(agent_files.AgentUploadError) as exc_info:
        _run_upload_with_transport(transport)
    assert exc_info.value.transient is True
    assert backend.connected == [
        ("93.184.216.34", 443),
        ("1.1.1.1", 443),
    ]


def test_pinned_backend_rejects_unix_sockets() -> None:
    backend = agent_files._PinnedAsyncNetworkBackend(
        PUBLIC,
        backend=_RecordingNetworkBackend(),
    )
    with pytest.raises(httpcore.ConnectError):
        asyncio.run(backend.connect_unix_socket("/tmp/not-used"))


def test_pinned_backend_delegates_sleep() -> None:
    backend = agent_files._PinnedAsyncNetworkBackend(
        PUBLIC,
        backend=_RecordingNetworkBackend(),
    )
    asyncio.run(backend.sleep(0))


def test_resolve_public_addresses_rejects_ipv6_literal() -> None:
    with pytest.raises(agent_files.AgentAccessError):
        agent_files.resolve_public_addresses("2001:4860:4860::8888", _resolve)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "169.254.1.1",
        "224.0.0.1",
        "::1",
        "ff02::1",
        "::ffff:127.0.0.1",
        "64:ff9b::7f00:1",
    ],
)
def test_pinned_transport_rejects_non_public_addresses(address: str) -> None:
    with pytest.raises(ValueError):
        agent_files.PinnedAsyncHTTPTransport(
            (address,),
            expected_host="agent.example.com",
            network_backend=_RecordingNetworkBackend(),
        )


def test_pinned_transport_rejects_host_mismatch() -> None:
    transport = agent_files.PinnedAsyncHTTPTransport(
        PUBLIC,
        expected_host="other.example.com",
        network_backend=_RecordingNetworkBackend(),
    )
    with pytest.raises(agent_files.AgentUploadError):
        _run_upload_with_transport(transport)


def test_pinned_transport_rejects_redirects() -> None:
    transport = agent_files.PinnedAsyncHTTPTransport(
        PUBLIC,
        expected_host="agent.example.com",
        network_backend=_RecordingNetworkBackend(status=302),
    )
    with pytest.raises(agent_files.AgentUploadError, match="إعادة التوجيه"):
        _run_upload_with_transport(transport)
