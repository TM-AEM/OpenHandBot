"""Agent Server file upload under the owner-accepted origin-trust risk.

The destination is discovered from the exact OpenHands conversation's sandbox
metadata. It is never supplied by Telegram input. The session key stays in memory
and is sent only in ``X-Session-API-Key`` to the discovered endpoint.
"""
from __future__ import annotations

import ipaddress
import posixpath
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import httpx

AGENT_SERVER_NAME = "AGENT_SERVER"
UPLOAD_PATH = "/api/file/upload"
UPLOAD_TIMEOUT_SECONDS = 60.0
MAX_REMOTE_FILE_BYTES = 3 * 1024 * 1024
MAX_REMOTE_PATH_LEN = 1024
MAX_URL_LEN = 2048

_HOST_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._~-]+$")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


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
    session_api_key: str
    sandbox_id: str


def _fail(message: str) -> None:
    raise AgentAccessError(message)


def _has_forbidden_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _validate_host(host: str) -> None:
    if not host or len(host) > 253 or host.startswith(".") or host.endswith("."):
        _fail("Agent Server host is invalid")
    if ".." in host or any(ch.isspace() for ch in host):
        _fail("Agent Server host is invalid")

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        # The owner accepted hostname-origin risk, not a local-network SSRF path.
        if not address.is_global:
            _fail("Agent Server host is not a public address")
        return

    labels = host.split(".")
    if len(labels) < 2:
        _fail("Agent Server host must be a fully-qualified name")
    if any(not _HOST_LABEL_RE.match(label) for label in labels):
        _fail("Agent Server host is invalid")


def validate_agent_base_url(raw: object) -> str:
    """Return a normalized HTTPS/443 Agent Server base URL or fail closed."""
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
    _validate_host(host.lower())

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

    return urlunsplit(("https", host.lower(), path.rstrip("/"), "", ""))


def _base_from_conversation_url(raw: object) -> str:
    if not isinstance(raw, str):
        _fail("Conversation URL is missing")
    marker = "/api/conversations/"
    index = raw.find(marker)
    if index <= 0:
        _fail("Conversation URL is invalid")
    return validate_agent_base_url(raw[:index])


def discover_agent_access(
    conversation: object, expected_conversation_id: str
) -> AgentAccess:
    """Discover the exact conversation's sandbox Agent Server endpoint and key.

    The preferred source is ``sandbox.exposed_urls`` with exactly one
    ``AGENT_SERVER`` entry. ``conversation_url`` is accepted as a compatibility
    fallback because the Cloud API exposes the same runtime origin there. The
    conversation id must match the requested id, and the key is read from the
    sandbox object or the legacy top-level conversation field.
    """
    if not isinstance(conversation, dict):
        _fail("Conversation metadata is missing")
    conversation_id = conversation.get("id")
    if not isinstance(conversation_id, str) or conversation_id != expected_conversation_id:
        _fail("Conversation metadata does not match the target conversation")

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
        base_url = validate_agent_base_url(matches[0].get("url"))
    else:
        base_url = _base_from_conversation_url(conversation.get("conversation_url"))

    key = sandbox.get("session_api_key")
    if key is None:
        key = conversation.get("session_api_key")
    if not isinstance(key, str):
        _fail("Session API key is missing")
    key = key.strip()
    if not key or len(key) > 4096 or any(ord(ch) < 0x21 or ord(ch) > 0x7E for ch in key):
        _fail("Session API key is invalid")

    return AgentAccess(base_url=base_url, session_api_key=key, sandbox_id=sandbox_id)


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
    path = f"/workspace/uploads/{conversation_id}/{batch_id}/{filename}"
    if len(path) > MAX_REMOTE_PATH_LEN or posixpath.normpath(path) != path:
        raise AgentUploadError("مسار الملف البعيد غير صالح.", transient=False)
    if not path.startswith("/workspace/uploads/"):
        raise AgentUploadError("مسار الملف البعيد خارج مساحة الرفع.", transient=False)
    return path


def _upload_filename(remote_path: str) -> str:
    return remote_path.rsplit("/", 1)[-1] or "file"


async def upload_file(
    access: AgentAccess,
    remote_path: str,
    data: bytes,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Upload one bounded file to the documented Agent Server endpoint.

    Only ``X-Session-API-Key`` is sent. The Cloud ``Authorization`` header is never
    constructed here. Redirects, including same-origin redirects, are rejected.
    The response must be a JSON object with ``file_size`` equal to the uploaded
    byte count; anything else fails closed.
    """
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

    base_url = validate_agent_base_url(access.base_url)
    url = f"{base_url}{UPLOAD_PATH}"
    headers = {"X-Session-API-Key": access.session_api_key}
    try:
        async with httpx.AsyncClient(
            timeout=UPLOAD_TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        ) as client:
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
    "safe_remote_filename",
    "upload_file",
    "validate_agent_base_url",
]
