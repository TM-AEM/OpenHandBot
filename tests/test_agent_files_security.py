"""OHB2-FILE-SENDING security hardening: F-01 through F-09 regression tests."""
from __future__ import annotations

import asyncio
import hashlib
import threading
from datetime import datetime, timezone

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
        await agent_files.upload_file(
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
        await agent_files.upload_file(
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
        await agent_files.upload_file(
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
        await agent_files.upload_file(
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
        await agent_files.upload_file(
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
        await agent_files.upload_file(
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
