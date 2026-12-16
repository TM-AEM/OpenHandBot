"""Agent Server file upload under the owner-accepted origin-trust risk.

The destination is discovered from the exact OpenHands conversation's sandbox
metadata. It is never supplied by Telegram input. The session key stays in memory
and is sent only in ``X-Session-API-Key`` to the discovered endpoint.
"""
from __future__ import annotations

import asyncio
import ipaddress
import posixpath
import re
import socket
import ssl
import time
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

import httpcore
import httpx

AGENT_SERVER_NAME = "AGENT_SERVER"
UPLOAD_PATH = "/api/file/upload"
UPLOAD_TIMEOUT_SECONDS = 60.0
MAX_REMOTE_FILE_BYTES = 3 * 1024 * 1024
MAX_URL_LEN = 2048

_HOST_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._~-]+$")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_NUMERIC_HOST_RE = re.compile(r"^[0-9.]+$")
_NAT64_WELL_KNOWN = ipaddress.ip_network("64:ff9b::/96")
_NAT64_LOCAL_USE = ipaddress.ip_network("64:ff9b:1::/48")
_RESERVED_HOST_SUFFIXES = frozenset(
    {
        "localhost",
        "local",
        "internal",
        "home.arpa",
        "arpa",
        "lan",
        "corp",
        "intranet",
        "localdomain",
        "test",
        "example",
        "invalid",
        "onion",
    }
)
# Curated public suffixes that must never be used as a dot-suffix allowlist entry.
# Exact hosts are preferred; this list is intentionally conservative, not a full PSL.
_PUBLIC_SUFFIXES = frozenset(
    {
        "co.uk", "org.uk", "ac.uk", "gov.uk",
        "com.au", "net.au", "org.au", "edu.au", "gov.au",
        "co.nz", "net.nz", "org.nz",
        "co.jp", "ne.jp", "or.jp", "ac.jp", "go.jp",
        "co.in", "net.in", "org.in",
        "co.za", "org.za", "net.za",
        "com.br", "net.br", "org.br",
        "com.cn", "net.cn", "org.cn",
        "com.hk", "com.sg", "com.tw", "com.my", "com.ph", "com.pk",
        "com.ng", "com.eg", "com.sa", "com.qa", "com.kw", "com.om",
        "com.bh", "com.jo", "com.lb", "co.il", "co.kr", "co.id", "co.th",
        "co.ke", "co.ug", "co.ve", "com.ua", "com.vn", "com.bd", "com.np",
        "com.lk", "com.cy", "com.mt", "com.gr", "com.mx", "com.ar",
        "com.co", "com.pe", "com.tr",
        "github.io", "pages.dev", "workers.dev", "vercel.app",
        "netlify.app", "herokuapp.com", "cloudfront.net",
        "azurewebsites.net", "appspot.com", "blogspot.com", "wordpress.com",
    }
)


class AgentAccessError(RuntimeError):
    """The conversation does not contain one valid Agent Server access record."""


class AgentUploadError(RuntimeError):
    """A safe, non-secret-bearing upload failure.

    ``transient`` is true only when the operation can be retried without proving
    that a remote upload was rejected. Callers must not retry ambiguous outcomes
    blindly beyond the existing bounded outbox policy.
    """

    def __init__(self, message: str, *, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = bool(transient)


@dataclass(frozen=True)
class AgentAccess:
    base_url: str
    session_api_key: str = field(repr=False)
    sandbox_id: str
    allowed_hosts: tuple[str, ...] = ()
    resolved_addresses: tuple[str, ...] = ()


class _PinnedAsyncNetworkBackend(httpcore.AsyncNetworkBackend):
    """Network backend that connects only to a pre-validated address set.

    ``httpcore`` still builds the request authority and TLS ``server_hostname``
    from the original URL. Only the TCP destination is replaced here.
    """

    def __init__(
        self,
        addresses: Sequence[str],
        *,
        expected_host: str | None = None,
        backend: httpcore.AsyncNetworkBackend | None = None,
    ) -> None:
        parsed = tuple(ipaddress.ip_address(address) for address in addresses)
        if not parsed or any(not _is_public_address(address) for address in parsed):
            raise ValueError("pinned transport requires only public addresses")
        self._addresses = tuple(str(address) for address in parsed)
        self._expected_host = expected_host.lower() if expected_host else None
        self._backend = backend or httpcore.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Sequence[tuple] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        if self._expected_host is not None and host.lower() != self._expected_host:
            raise httpcore.ConnectError("pinned transport host mismatch")
        deadline = None if timeout is None else time.monotonic() + timeout
        last_error: Exception = httpcore.ConnectError("no pinned address available")
        for address in self._addresses:
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            try:
                return await self._backend.connect_tcp(
                    address,
                    port,
                    timeout=remaining,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except (httpcore.ConnectError, httpcore.ConnectTimeout, OSError) as exc:
                last_error = exc
        raise last_error

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Sequence[tuple] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise httpcore.ConnectError("unix sockets are not allowed for pinned uploads")

    async def sleep(self, seconds: float) -> None:
        await self._backend.sleep(seconds)


class PinnedAsyncHTTPTransport(httpx.AsyncHTTPTransport):
    """HTTPS transport whose TCP destination is fixed to validated IP addresses.

    HTTPX 0.28.1 exposes no public ``network_backend`` parameter on
    ``AsyncHTTPTransport``. We therefore replace its private ``httpcore`` pool
    with an equivalent pool that uses :class:`_PinnedAsyncNetworkBackend`.
    The URL hostname remains the HTTP authority and TLS identity; only
    ``connect_tcp`` is pinned.
    """

    def __init__(
        self,
        pinned_addresses: Sequence[str],
        *,
        expected_host: str | None = None,
        network_backend: httpcore.AsyncNetworkBackend | None = None,
        verify: bool | str | ssl.SSLContext | None = True,
        trust_env: bool = False,
        limits: httpx.Limits | None = None,
        retries: int = 0,
    ) -> None:
        limits = limits or httpx.Limits()
        super().__init__(
            verify=verify,
            trust_env=trust_env,
            http1=True,
            http2=False,
            limits=limits,
            retries=retries,
        )
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(verify=verify, trust_env=trust_env),
            max_connections=limits.max_connections,
            max_keepalive_connections=limits.max_keepalive_connections,
            keepalive_expiry=limits.keepalive_expiry,
            http1=True,
            http2=False,
            retries=retries,
            network_backend=_PinnedAsyncNetworkBackend(
                pinned_addresses,
                expected_host=expected_host,
                backend=network_backend,
            ),
        )


def _fail(message: str) -> None:
    raise AgentAccessError(message)


def _has_forbidden_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _normalise_host(raw: str) -> str:
    if not isinstance(raw, str):
        _fail("Agent Server host is invalid")
    host = raw.strip().lower()
    if (
        not host
        or len(host) > 253
        or host.startswith(".")
        or host.endswith(".")
        or ".." in host
        or not host.isascii()
        or "%" in host
        or any(ch.isspace() or ord(ch) < 0x21 or ord(ch) == 0x7F for ch in host)
    ):
        _fail("Agent Server host is invalid")
    return host


def _embedded_ipv4(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> ipaddress.IPv4Address | None:
    """Return the IPv4 address carried by an IPv4-mapped or NAT64 IPv6 address."""
    if not isinstance(address, ipaddress.IPv6Address):
        return None
    if address.ipv4_mapped is not None:
        return address.ipv4_mapped
    if address in _NAT64_WELL_KNOWN or address in _NAT64_LOCAL_USE:
        return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
    return None


def _is_public_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Public-unicast address policy shared by URL hosts and DNS answers.

    Multicast and reserved ranges are rejected. The well-known NAT64 prefix is
    accepted only when its embedded IPv4 address is public; the local-use NAT64
    prefix is always rejected because it is not globally scoped.
    """
    if address.is_multicast:
        return False
    embedded = _embedded_ipv4(address)
    if embedded is not None:
        if not _is_public_address(embedded):
            return False
        if isinstance(address, ipaddress.IPv6Address):
            if address in _NAT64_LOCAL_USE:
                return False
            if address in _NAT64_WELL_KNOWN:
                return True
    if address.is_reserved:
        return False
    return address.is_global


def _is_ipv6_literal(host: str) -> bool:
    try:
        return isinstance(ipaddress.ip_address(host), ipaddress.IPv6Address)
    except ValueError:
        return False


def _validate_host(host: str) -> str:
    """Validate a canonical public host; return the normalized form.

    Numeric-looking names are rejected before DNS. Python's ``ip_address`` accepts
    canonical IPv4 only, so ``127.1``, ``10.1``, ``0x7f000001`` and similar
    shortened/alternate forms are rejected as ambiguous instead of being treated as
    ordinary DNS names.
    """
    host = _normalise_host(host)
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        labels = host.split(".")
        if len(labels) < 2:
            _fail("Agent Server host must be a fully-qualified name")
        if _NUMERIC_HOST_RE.match(host):
            _fail("Agent Server host has an ambiguous numeric form")
        for label in labels:
            if label.isdigit() or label.startswith(("0x", "0X")):
                _fail("Agent Server host has an ambiguous numeric label")
            if not _HOST_LABEL_RE.match(label):
                _fail("Agent Server host is invalid")
        if any(host == suffix or host.endswith("." + suffix) for suffix in _RESERVED_HOST_SUFFIXES):
            _fail("Agent Server host is a reserved or internal name")
        return host

    # The owner accepted hostname-origin risk, not a local-network SSRF path.
    if not _is_public_address(address):
        _fail("Agent Server host is not a public address")
    return str(address)


def parse_host_allowlist(raw: object) -> tuple[str, ...]:
    """Parse exact hosts and ``.suffix`` entries; fail closed on unsafe syntax.

    ``.example.com`` matches subdomains only (``a.example.com``), never the apex
    ``example.com`` and never a lookalike such as ``evil-example.com``. Known
    public suffixes such as ``.co.uk`` are rejected; exact hosts are preferred.
    """
    if raw is None:
        return ()
    if isinstance(raw, str):
        entries: Sequence[object] = raw.split(",")
    elif isinstance(raw, (tuple, list, set, frozenset)):
        entries = list(raw)
    else:
        _fail("Agent Server host allowlist is invalid")

    normalized: set[str] = set()
    for item in entries:
        if not isinstance(item, str):
            _fail("Agent Server host allowlist is invalid")
        entry = item.strip().lower()
        if not entry:
            continue
        if any(ch in entry for ch in "*/:@"):
            _fail("Agent Server host allowlist entry is invalid")
        if entry.startswith("."):
            base = entry[1:]
            if not base:
                _fail("Agent Server host allowlist suffix is invalid")
            try:
                ipaddress.ip_address(base)
            except ValueError:
                pass
            else:
                _fail("Agent Server host allowlist suffix must be a hostname")
            host = _validate_host(base)
            if host in _PUBLIC_SUFFIXES:
                _fail("Agent Server host allowlist suffix is a public suffix")
            normalized.add("." + host)
        else:
            host = _validate_host(entry)
            if host in _PUBLIC_SUFFIXES:
                _fail("Agent Server host allowlist entry is a public suffix")
            normalized.add(host)
    return tuple(sorted(normalized))


def host_allowed(host: str, allowed_hosts: Sequence[str]) -> bool:
    host = _normalise_host(host)
    for entry in allowed_hosts:
        if entry.startswith("."):
            if len(host) > len(entry) and host.endswith(entry):
                return True
        elif host == entry:
            return True
    return False


def resolve_host_addresses(host: str) -> tuple[str, ...]:
    """Default DNS resolver used by the outbox worker (blocking; run in a thread)."""
    infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(info[4][0] for info in infos))


def resolve_public_addresses(
    host: str, resolver: Callable[[str], Sequence[str]]
) -> tuple[str, ...]:
    """Resolve a DNS hostname and require every answer to pass the IP policy."""
    host = _validate_host(host)
    if _is_ipv6_literal(host):
        _fail("Agent Server host must be a DNS name, not an IPv6 literal")
    try:
        raw_addresses = resolver(host)
    except Exception as exc:  # noqa: BLE001 — resolution failure is fail-closed
        raise AgentAccessError("Agent Server host resolution failed") from exc
    if not isinstance(raw_addresses, (tuple, list, set, frozenset)):
        _fail("Agent Server host resolution returned an invalid result")
    addresses: list[str] = []
    for raw in raw_addresses:
        if not isinstance(raw, str):
            _fail("Agent Server host resolution returned an invalid address")
        try:
            address = ipaddress.ip_address(raw)
        except ValueError as exc:
            raise AgentAccessError("Agent Server host resolution returned an invalid address") from exc
        if not _is_public_address(address):
            _fail("Agent Server host resolves to a non-public address")
        addresses.append(str(address))
    if not addresses:
        _fail("Agent Server host resolution returned no addresses")
    return tuple(sorted(set(addresses)))


def validate_agent_base_url(
    raw: object,
    *,
    allowed_hosts: Sequence[str] | None = None,
    resolved_addresses: Sequence[str] | None = None,
) -> str:
    """Return a normalized HTTPS/443 Agent Server base URL or fail closed.

    ``allowed_hosts`` is optional for structural validation; production callers pass
    the owner-approved policy. ``resolved_addresses`` is optional and, when present,
    every address must be global.
    """
    if not isinstance(raw, str):
        _fail("Agent Server URL is missing")
    value = raw.strip()
    if not value or len(value) > MAX_URL_LEN or _has_forbidden_chars(value):
        _fail("Agent Server URL is invalid")
    if "\\" in value:
        _fail("Agent Server URL contains an unsafe separator")

    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError as exc:
        raise AgentAccessError("Agent Server URL is invalid") from exc

    if parts.scheme.lower() != "https":
        _fail("Agent Server URL must use HTTPS")
    if parts.username is not None or parts.password is not None:
        _fail("Agent Server URL must not contain userinfo")
    if parts.query or parts.fragment:
        _fail("Agent Server URL must not contain query or fragment")
    if port not in (None, 443):
        _fail("Agent Server URL must use port 443")
    host = parts.hostname
    if not host:
        _fail("Agent Server URL has no host")
    host = _validate_host(host)
    if _is_ipv6_literal(host):
        _fail("Agent Server URL must use a DNS hostname, not an IPv6 literal")

    if allowed_hosts is not None:
        policy = parse_host_allowlist(allowed_hosts)
        if not policy or not host_allowed(host, policy):
            _fail("Agent Server host is not in the owner-approved allowlist")
    if resolved_addresses is not None:
        if not isinstance(resolved_addresses, (tuple, list, set, frozenset)):
            _fail("Agent Server resolved addresses are invalid")
        checked = []
        for raw_address in resolved_addresses:
            if not isinstance(raw_address, str):
                _fail("Agent Server resolved addresses are invalid")
            try:
                address = ipaddress.ip_address(raw_address)
            except ValueError as exc:
                raise AgentAccessError("Agent Server resolved addresses are invalid") from exc
            if not _is_public_address(address):
                _fail("Agent Server host resolves to a non-public address")
            checked.append(str(address))
        if not checked:
            _fail("Agent Server resolved addresses are empty")

    path = parts.path or ""
    if path and path != "/":
        if not path.startswith("/") or "%" in path or "//" in path:
            _fail("Agent Server URL path is invalid")
        segments = path.strip("/").split("/")
        if any(
            not segment
            or segment in (".", "..")
            or not _SAFE_SEGMENT_RE.match(segment)
            for segment in segments
        ):
            _fail("Agent Server URL path is invalid")
        path = "/" + "/".join(segments)
    else:
        path = ""

    return urlunsplit(("https", host, path.rstrip("/"), "", ""))


def _base_from_conversation_url(
    raw: object, *, allowed_hosts: Sequence[str]
) -> str:
    if not isinstance(raw, str):
        _fail("Conversation URL is missing")
    marker = "/api/conversations/"
    index = raw.find(marker)
    if index <= 0:
        _fail("Conversation URL is invalid")
    return validate_agent_base_url(raw[:index], allowed_hosts=allowed_hosts)


def discover_agent_access(
    conversation: object,
    expected_conversation_id: str,
    *,
    allowed_hosts: Sequence[str],
    resolver: Callable[[str], Sequence[str]],
) -> AgentAccess:
    """Discover the exact conversation's sandbox Agent Server endpoint and key.

    The preferred source is ``sandbox.exposed_urls`` with exactly one
    ``AGENT_SERVER`` entry. ``conversation_url`` is accepted as a compatibility
    fallback because the Cloud API exposes the same runtime origin there. The
    conversation id must match the requested id, the host must be in the explicit
    owner allowlist, every resolved address must be public, and the key is read
    from the sandbox object or the legacy top-level conversation field.
    """
    if not isinstance(conversation, dict):
        _fail("Conversation metadata is missing")
    conversation_id = conversation.get("id")
    if not isinstance(conversation_id, str) or conversation_id != expected_conversation_id:
        _fail("Conversation metadata does not match the target conversation")

    policy = parse_host_allowlist(allowed_hosts)
    if not policy:
        _fail("Agent Server host allowlist is missing")
    if not callable(resolver):
        _fail("Agent Server DNS resolver is missing")

    sandbox = conversation.get("sandbox")
    if not isinstance(sandbox, dict):
        sandbox = {}

    sandbox_id = sandbox.get("id") or conversation.get("sandbox_id") or ""
    if not isinstance(sandbox_id, str) or len(sandbox_id) > 256:
        _fail("Sandbox id is invalid")
    sandbox_id = sandbox_id.strip()

    exposed_urls = sandbox.get("exposed_urls")
    matches: list[dict] = []
    if isinstance(exposed_urls, list):
        matches = [
            entry
            for entry in exposed_urls
            if isinstance(entry, dict) and entry.get("name") == AGENT_SERVER_NAME
        ]
    if len(matches) > 1:
        _fail("Expected exactly one AGENT_SERVER exposed URL")
    if matches:
        base_url = validate_agent_base_url(
            matches[0].get("url"), allowed_hosts=policy
        )
    else:
        base_url = _base_from_conversation_url(
            conversation.get("conversation_url"), allowed_hosts=policy
        )

    host = urlsplit(base_url).hostname
    resolved_addresses = resolve_public_addresses(host, resolver)

    key = sandbox.get("session_api_key")
    if key is None:
        key = conversation.get("session_api_key")
    if not isinstance(key, str):
        _fail("Session API key is missing")
    key = key.strip()
    if not key or len(key) > 4096 or any(ord(ch) < 0x21 or ord(ch) > 0x7E for ch in key):
        _fail("Session API key is invalid")

    return AgentAccess(
        base_url=base_url,
        session_api_key=key,
        sandbox_id=sandbox_id,
        allowed_hosts=policy,
        resolved_addresses=resolved_addresses,
    )


def safe_remote_filename(display_name: object, index: int) -> str:
    """Return a single safe path component; never trust the Telegram name as a path."""
    raw = display_name if isinstance(display_name, str) else ""
    raw = raw.replace("\\", "/").rsplit("/", 1)[-1]
    raw = unicodedata.normalize("NFKC", raw)
    raw = _SAFE_FILENAME_RE.sub("_", raw).strip("._")
    if not raw:
        raw = f"file-{index:02d}"
    if len(raw) > 120:
        raw = raw[:120].rstrip("._") or f"file-{index:02d}"
    return f"{index:02d}-{raw}"


def build_remote_path(
    conversation_id: str,
    batch_id: str,
    index: int,
    display_name: object,
) -> str:
    """Build the fixed workspace path, rejecting any unsafe component."""
    if not isinstance(conversation_id, str) or not _SAFE_ID_RE.match(conversation_id):
        raise AgentUploadError("معرّف المحادثة غير صالح لإرسال المرفقات.", transient=False)
    if not isinstance(batch_id, str) or not _SAFE_ID_RE.match(batch_id):
        raise AgentUploadError("معرّف دفعة المرفقات غير صالح.", transient=False)
    if not isinstance(index, int) or isinstance(index, bool) or index <= 0:
        raise AgentUploadError("فهرس الملف غير صالح.", transient=False)

    filename = safe_remote_filename(display_name, index)
    return f"/workspace/uploads/{conversation_id}/{batch_id}/{filename}"


def _upload_filename(remote_path: str) -> str:
    return remote_path.rsplit("/", 1)[-1]


async def _upload_file_impl(
    access: AgentAccess,
    remote_path: str,
    data: bytes,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    resolver: Callable[[str], Sequence[str]] | None = None,
) -> None:
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise AgentUploadError("الملف فاضي أو غير صالح.", transient=False)
    if len(data) > MAX_REMOTE_FILE_BYTES:
        raise AgentUploadError("حجم الملف أكبر من الحد المسموح.", transient=False)
    if (
        not isinstance(remote_path, str)
        or not remote_path.startswith("/workspace/uploads/")
        or posixpath.normpath(remote_path) != remote_path
        or "\\" in remote_path
        or "%" in remote_path
    ):
        raise AgentUploadError("مسار الملف البعيد غير صالح.", transient=False)
    if not access.allowed_hosts:
        raise AgentUploadError("قائمة مضيفي Agent Server غير مضبوطة.", transient=False)
    if not access.resolved_addresses:
        raise AgentUploadError("عنوان Agent Server غير متحقّق.", transient=False)

    try:
        base_url = validate_agent_base_url(
            access.base_url,
            allowed_hosts=access.allowed_hosts,
            resolved_addresses=access.resolved_addresses,
        )
        host = urlsplit(base_url).hostname
        pinned_addresses = access.resolved_addresses
        if resolver is not None:
            fresh = await asyncio.to_thread(resolve_public_addresses, host, resolver)
            if set(fresh) != set(access.resolved_addresses):
                raise AgentAccessError("Agent Server DNS answer changed")
            pinned_addresses = fresh
    except AgentAccessError as exc:
        raise AgentUploadError("بيانات Agent Server غير صالحة.", transient=False) from exc

    url = f"{base_url}{UPLOAD_PATH}"
    headers = {"X-Session-API-Key": access.session_api_key}
    try:
        # Only the private test helper supplies a transport; production always pins.
        owns_transport = transport is None
        if owns_transport:
            transport = PinnedAsyncHTTPTransport(
                pinned_addresses,
                expected_host=host,
            )
        try:
            client = httpx.AsyncClient(
                timeout=UPLOAD_TIMEOUT_SECONDS,
                follow_redirects=False,
                trust_env=False,
                verify=True,
                transport=transport,
            )
        except BaseException:
            if owns_transport:
                try:
                    await transport.aclose()
                except BaseException:
                    # The constructor failure is the primary error; never mask it.
                    pass
            raise
        async with client:
            response = await client.post(
                url,
                params={"path": remote_path},
                headers=headers,
                files={
                    "file": (
                        _upload_filename(remote_path),
                        bytes(data),
                        "application/octet-stream",
                    )
                },
            )
    except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
        raise AgentUploadError("تعذّر الوصول لخدمة رفع الملفات.", transient=True) from exc
    except httpx.HTTPError as exc:
        raise AgentUploadError("تعذّر الوصول لخدمة رفع الملفات.", transient=True) from exc
    except Exception as exc:  # noqa: BLE001 — no raw URL/key/body in the message
        raise AgentUploadError("تعذّر رفع الملف.", transient=False) from exc

    status = response.status_code
    if 300 <= status < 400:
        raise AgentUploadError("رفض خادم الملفات إعادة التوجيه.", transient=False)
    if status in (401, 403):
        # A fresh conversation lookup on the next bounded attempt may get a new key.
        raise AgentUploadError("تعذّر اعتماد رفع الملف.", transient=True)
    if status == 429 or 500 <= status < 600:
        raise AgentUploadError("خدمة رفع الملفات غير متاحة مؤقتًا.", transient=True)
    if not 200 <= status < 300:
        raise AgentUploadError("رفض خادم الملفات عملية الرفع.", transient=False)

    try:
        payload = response.json()
    except ValueError as exc:
        raise AgentUploadError("رد غير صالح من خادم الملفات.", transient=False) from exc
    if not isinstance(payload, dict):
        raise AgentUploadError("رد غير صالح من خادم الملفات.", transient=False)
    file_size = payload.get("file_size")
    if isinstance(file_size, bool) or not isinstance(file_size, int):
        raise AgentUploadError("رد خادم الملفات لا يحتوي حجمًا موثوقًا.", transient=False)
    if file_size != len(data):
        raise AgentUploadError("حجم الملف المؤكد لا يطابق المرسل.", transient=False)


async def upload_file(
    access: AgentAccess,
    remote_path: str,
    data: bytes,
    *,
    resolver: Callable[[str], Sequence[str]] | None = None,
) -> None:
    """Upload one bounded file to the documented Agent Server endpoint.

    Only ``X-Session-API-Key`` is sent. The Cloud ``Authorization`` header is never
    constructed here. Redirects, including same-origin redirects, are rejected.
    The response must be a JSON object with ``file_size`` equal to the uploaded
    byte count; anything else fails closed. If ``resolver`` is supplied, DNS is
    re-checked immediately before the request and a changed answer fails closed.

    This is the production entry point: it always constructs the pinned transport.
    A transport override is intentionally not part of this API.
    """
    await _upload_file_impl(access, remote_path, data, resolver=resolver)


async def _upload_file_with_test_transport(
    access: AgentAccess,
    remote_path: str,
    data: bytes,
    *,
    transport: httpx.AsyncBaseTransport,
    resolver: Callable[[str], Sequence[str]] | None = None,
) -> None:
    """Private test seam; never exported and never used by production callers."""
    if transport is None:
        raise TypeError("test transport is required")
    await _upload_file_impl(
        access,
        remote_path,
        data,
        transport=transport,
        resolver=resolver,
    )


__all__ = [
    "AGENT_SERVER_NAME",
    "AgentAccess",
    "AgentAccessError",
    "AgentUploadError",
    "UPLOAD_PATH",
    "UPLOAD_TIMEOUT_SECONDS",
    "MAX_REMOTE_FILE_BYTES",
    "build_remote_path",
    "discover_agent_access",
    "host_allowed",
    "parse_host_allowlist",
    "resolve_host_addresses",
    "resolve_public_addresses",
    "safe_remote_filename",
    "upload_file",
    "validate_agent_base_url",
]
