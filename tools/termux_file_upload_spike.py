#!/usr/bin/env python3
"""OHB2-FILE-SENDING-P0 Phase 0 Agent Server upload spike.

The spike performs exactly one upload attempt against a test conversation. It
never executes .env contents and never sends the Cloud bearer token to a
destination outside the hard-coded OpenHands Cloud allowlist.

This module is intentionally importable so the pure parsing and validation
logic can be tested without network access.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, Sequence

DEFAULT_CLOUD_BASE = "https://app.all-hands.dev"
TRUSTED_CLOUD_HOSTS = frozenset({"app.all-hands.dev"})
# Gate G1/B2: no provider-committed, stable Agent Server origin allowlist is
# documented or derivable from this repository. Do not populate this from .env
# or guess a hostname; a code change requires authoritative owner evidence.
APPROVED_AGENT_HOST_SUFFIXES: frozenset[str] = frozenset()
SUPPORTED_KEYS = frozenset(
    {
        "OPENHANDS_API_KEY",
        "OPENHANDS_AGENT_HOST_SUFFIXES",
        "SPIKE_CONVERSATION_ID",
        "OPENHANDS_BASE_URL",
    }
)
REQUIRED_KEYS = (
    "OPENHANDS_API_KEY",
    "OPENHANDS_AGENT_HOST_SUFFIXES",
    "SPIKE_CONVERSATION_ID",
)
REMOTE_PATH = "/workspace/uploads/spike/test.txt"
MAX_RESPONSE_BYTES = 1_048_576
KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
CONVERSATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
FORBIDDEN_VALUE_CHARS = frozenset("$`;&|<>()\\{}[]*?!#\"'")
EXECUTABLE_VALUE_CHARS = frozenset("$`;&|<>()\\\r\n\x00")


class SpikeError(RuntimeError):
    """A sanitized, user-facing spike failure."""


@dataclass(frozen=True)
class SpikeConfig:
    api_key: str
    suffixes: tuple[str, ...]
    conversation_id: str
    base_url: str


@dataclass(frozen=True)
class AgentEndpoint:
    base: str
    host: str


def _fail(message: str) -> None:
    raise SpikeError(message)


def _has_control(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _require_agent_trust_boundary() -> None:
    if not APPROVED_AGENT_HOST_SUFFIXES:
        _fail(
            "Agent Server trust boundary is not established (Gate G1/B2); "
            "Phase 0 is blocked"
        )


def _reject_shell_syntax(value: str, line_number: int) -> None:
    if any(ch in FORBIDDEN_VALUE_CHARS for ch in value):
        _fail(f"unsupported shell syntax in .env value on line {line_number}")


def _reject_executable_syntax(value: str, line_number: int) -> None:
    if any(ch in EXECUTABLE_VALUE_CHARS for ch in value) or _has_control(value):
        _fail(f"unsupported shell syntax in .env value on line {line_number}")


def _parse_value(value: str, line_number: int) -> str:
    if not value:
        _fail(f"malformed .env value on line {line_number}")
    if value[0] in {"'", '"'} or value[-1] in {"'", '"'}:
        if len(value) < 2 or value[0] != value[-1]:
            _fail(f"malformed quoted .env value on line {line_number}")
        value = value[1:-1]
        if not value or "'" in value or '"' in value:
            _fail(f"malformed quoted .env value on line {line_number}")
    _reject_shell_syntax(value, line_number)
    if _has_control(value) or any(ch.isspace() for ch in value):
        _fail(f"whitespace or control character in .env value on line {line_number}")
    return value


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse only supported KEY=VALUE entries without evaluating the file.

    Unknown syntactically valid keys are ignored. Every non-comment line must
    be a simple KEY=VALUE assignment; shell syntax is rejected for supported
    values and is never executed.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        _fail("missing or unreadable .env file (set ENV_FILE to its path)")

    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            _fail(f"malformed .env line {line_number}")
        key, value = line.split("=", 1)
        key = key.strip()
        if not KEY_RE.fullmatch(key):
            _fail(f"malformed .env key on line {line_number}")
        if key not in SUPPORTED_KEYS:
            # Unknown keys are never used, but executable shell syntax is
            # rejected there so the file cannot smuggle a command construct.
            _reject_executable_syntax(value, line_number)
            continue
        if key in values:
            _fail(f"duplicate .env key: {key}")
        values[key] = _parse_value(value, line_number)
    return values


def validate_hostname(host: str) -> str:
    host = host.strip().lower()
    if not host or len(host) > 253 or host.endswith("."):
        _fail("invalid hostname")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        _fail("IP-literal hostnames are not allowed")
    labels = host.split(".")
    if len(labels) < 2:
        _fail("invalid hostname")
    if all(label.isdigit() for label in labels):
        _fail("IP-literal or numeric hostnames are not allowed")
    for label in labels:
        if not label or len(label) > 63 or not HOST_LABEL_RE.fullmatch(label):
            _fail("invalid hostname")
    return host


def parse_suffixes(raw: str) -> tuple[str, ...]:
    suffixes: list[str] = []
    for part in raw.split(","):
        suffix = part.strip().lower()
        if not suffix:
            _fail("empty Agent Server host suffix")
        if not suffix.startswith(".") or suffix == ".":
            _fail("Agent Server host suffixes must start with a dot")
        if "*" in suffix or "?" in suffix:
            _fail("wildcard Agent Server host suffixes are not allowed")
        if ".." in suffix:
            _fail("malformed Agent Server host suffix")
        host = validate_hostname(suffix[1:])
        if len(host.split(".")) < 3:
            _fail("Agent Server host suffix is too broad")
        suffixes.append("." + host)
    if not suffixes:
        _fail("OPENHANDS_AGENT_HOST_SUFFIXES is empty")
    _require_agent_trust_boundary()
    for suffix in suffixes:
        if suffix not in APPROVED_AGENT_HOST_SUFFIXES:
            _fail("Agent Server host suffix is not in the fixed trust allowlist")
    return tuple(dict.fromkeys(suffixes))


def _url_parts(url: str, *, label: str):
    if (
        not isinstance(url, str)
        or not url
        or any(ch.isspace() for ch in url)
        or _has_control(url)
    ):
        _fail(f"{label} is malformed")
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        _fail(f"{label} is malformed")
    if parts.scheme != "https":
        _fail(f"{label} must use HTTPS")
    if parts.username or parts.password:
        _fail(f"{label} must not contain userinfo")
    if parts.query or parts.fragment:
        _fail(f"{label} must not contain a query or fragment")
    if port not in (None, 443):
        _fail(f"{label} must use port 443 or no explicit port")
    host = parts.hostname
    if not host:
        _fail(f"{label} is missing a hostname")
    return parts, validate_hostname(host), port


def validate_cloud_base_url(url: str) -> str:
    """Return the canonical Cloud base URL or fail before any key is sent."""
    parts, host, _port = _url_parts(url, label="OPENHANDS_BASE_URL")
    if host not in TRUSTED_CLOUD_HOSTS:
        _fail("OPENHANDS_BASE_URL is not an allowlisted OpenHands Cloud host")
    if parts.path not in ("", "/"):
        _fail("OPENHANDS_BASE_URL must not contain a path")
    return urllib.parse.urlunsplit(("https", host, "", "", ""))


def _host_matches_suffix(host: str, suffix: str) -> bool:
    return host.endswith(suffix) and host != suffix[1:]


def validate_conversation_url(
    url: str, suffixes: Sequence[str], expected_conversation_id: str
) -> AgentEndpoint:
    if not CONVERSATION_ID_RE.fullmatch(expected_conversation_id):
        _fail("SPIKE_CONVERSATION_ID has an invalid format")
    if expected_conversation_id in {".", ".."}:
        _fail("SPIKE_CONVERSATION_ID has an invalid format")

    _require_agent_trust_boundary()
    for suffix in suffixes:
        if suffix not in APPROVED_AGENT_HOST_SUFFIXES:
            _fail("conversation_url suffix is not in the fixed trust allowlist")

    parts, host, _port = _url_parts(url, label="conversation_url")
    if not any(_host_matches_suffix(host, suffix) for suffix in suffixes):
        _fail("conversation_url host is outside the approved Agent Server suffixes")

    path = parts.path
    if "\\" in path or "%" in path:
        _fail("conversation_url contains an encoded or ambiguous path")
    if urllib.parse.unquote(path) != path:
        _fail("conversation_url contains an encoded path")
    segments = path.split("/")
    if (
        len(segments) != 4
        or segments[0] != ""
        or segments[1] != "api"
        or segments[2] != "conversations"
        or segments[3] != expected_conversation_id
    ):
        _fail("conversation_url has an unexpected path")

    base = urllib.parse.urlunsplit((parts.scheme, parts.netloc, "", "", ""))
    return AgentEndpoint(base=base, host=host)


def load_config(env_file: Path) -> SpikeConfig:
    values = parse_env_file(env_file)
    for key in REQUIRED_KEYS:
        if key not in values:
            _fail(f"{key} is not set in .env")
    conversation_id = values["SPIKE_CONVERSATION_ID"]
    if not CONVERSATION_ID_RE.fullmatch(conversation_id) or conversation_id in {".", ".."}:
        _fail("SPIKE_CONVERSATION_ID has an invalid format")
    return SpikeConfig(
        api_key=values["OPENHANDS_API_KEY"],
        suffixes=parse_suffixes(values["OPENHANDS_AGENT_HOST_SUFFIXES"]),
        conversation_id=conversation_id,
        base_url=values.get("OPENHANDS_BASE_URL", DEFAULT_CLOUD_BASE),
    )


def parse_conversation_response(
    body: bytes, expected_conversation_id: str
) -> tuple[str, str]:
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        _fail("Cloud API response validation failed")
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict) and isinstance(data.get("items"), list):
        items = data["items"]
    else:
        _fail("Cloud API response validation failed")
    if len(items) != 1 or not isinstance(items[0], dict):
        _fail("Cloud API response validation failed")
    item = items[0]
    returned_id = item.get("id")
    url = item.get("conversation_url")
    session_key = item.get("session_api_key")
    if (
        returned_id != expected_conversation_id
        or not isinstance(url, str)
        or not url
        or not isinstance(session_key, str)
        or not session_key
        or _has_control(session_key)
    ):
        _fail("Cloud API response validation failed")
    return url, session_key


def parse_upload_response(body: bytes) -> int:
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        _fail("response validation failed (invalid JSON)")
    if not isinstance(data, dict):
        _fail("response validation failed (invalid JSON object)")
    value = data.get("file_size")
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _fail("response validation failed (file_size missing or invalid)")
    return value


def validate_upload_size(remote_size: int, local_size: int) -> None:
    if remote_size != local_size:
        _fail("response validation failed (file_size mismatch)")


def redact_text(text: str, secrets_to_redact: Sequence[str]) -> str:
    result = str(text)
    for secret in secrets_to_redact:
        if secret:
            result = result.replace(secret, "<redacted>")
    return result


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)


def request_bytes(
    url: str,
    method: str,
    headers: Mapping[str, str],
    data: bytes | None,
    timeout: int,
) -> tuple[int, bytes]:
    """Perform one request with redirects and environment proxies disabled."""
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _NoRedirect(),
    )
    request = urllib.request.Request(
        url,
        data=data,
        headers=dict(headers),
        method=method,
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            status = response.getcode()
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        status = exc.code
        body = exc.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, OSError, http.client.HTTPException):
        _fail("network request failed")
    if len(body) > MAX_RESPONSE_BYTES:
        _fail("response is too large")
    return status, body


def build_cloud_url(base_url: str, conversation_id: str) -> str:
    parts = urllib.parse.urlsplit(base_url)
    return urllib.parse.urlunsplit(
        (
            "https",
            parts.netloc,
            "/api/v1/app-conversations",
            urllib.parse.urlencode({"ids": conversation_id}),
            "",
        )
    )


def build_upload_url(endpoint: AgentEndpoint) -> str:
    parts = urllib.parse.urlsplit(endpoint.base)
    return urllib.parse.urlunsplit(
        (
            "https",
            parts.netloc,
            "/api/file/upload",
            urllib.parse.urlencode({"path": REMOTE_PATH}),
            "",
        )
    )


def build_multipart(content: bytes) -> tuple[str, bytes]:
    boundary = "----OpenHandBotSpike" + secrets.token_hex(16)
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="test.txt"\r\n'
        "Content-Type: text/plain\r\n\r\n"
    ).encode("ascii") + content + f"\r\n--{boundary}--\r\n".encode("ascii")
    return boundary, body


def fetch_agent_access(
    config: SpikeConfig,
    request: Callable[..., tuple[int, bytes]] = request_bytes,
) -> tuple[str, str]:
    base_url = validate_cloud_base_url(config.base_url)
    status, body = request(
        build_cloud_url(base_url, config.conversation_id),
        "GET",
        {"Authorization": f"Bearer {config.api_key}"},
        None,
        30,
    )
    if status != 200:
        _fail(f"Cloud API returned HTTP {status}")
    return parse_conversation_response(body, config.conversation_id)


def upload_file(
    endpoint: AgentEndpoint,
    session_key: str,
    content: bytes,
    request: Callable[..., tuple[int, bytes]] = request_bytes,
) -> tuple[int, int]:
    _require_agent_trust_boundary()
    parts, host, _port = _url_parts(endpoint.base, label="Agent Server base")
    if host != endpoint.host or parts.path not in ("", "/"):
        _fail("Agent Server base is malformed")
    if not any(_host_matches_suffix(host, suffix) for suffix in APPROVED_AGENT_HOST_SUFFIXES):
        _fail("Agent Server endpoint is not in the fixed trust allowlist")

    boundary, body = build_multipart(content)
    status, response_body = request(
        build_upload_url(endpoint),
        "POST",
        {
            "X-Session-API-Key": session_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        body,
        60,
    )
    if not 200 <= status < 300:
        _fail(f"upload returned HTTP {status}")
    return status, parse_upload_response(response_body)


def run(
    env_file: Path,
    request: Callable[..., tuple[int, bytes]] = request_bytes,
    output=sys.stdout,
) -> None:
    config: SpikeConfig | None = None
    session_key = ""
    try:
        config = load_config(env_file)
        # Validate the Cloud destination before the bearer token is used.
        base_url = validate_cloud_base_url(config.base_url)
        config = SpikeConfig(
            api_key=config.api_key,
            suffixes=config.suffixes,
            conversation_id=config.conversation_id,
            base_url=base_url,
        )
        conversation_url, session_key = fetch_agent_access(config, request)
        endpoint = validate_conversation_url(
            conversation_url,
            config.suffixes,
            config.conversation_id,
        )
        content = (
            "OpenHandBot Termux upload spike\n"
            f"created_at={datetime.now(timezone.utc).isoformat()}\n"
        ).encode("utf-8")
        upload_status, remote_size = upload_file(endpoint, session_key, content, request)
        validate_upload_size(remote_size, len(content))
    except SpikeError as exc:
        secrets_to_redact = [session_key]
        if config is not None:
            secrets_to_redact.append(config.api_key)
        raise SpikeError(redact_text(str(exc), secrets_to_redact)) from None

    print(f"upload_http_status={upload_status}", file=output)
    print(f"response_validation=file_size matches ({remote_size} bytes)", file=output)
    print(f"agent_server_hostname={endpoint.host}", file=output)
    print(
        "SPIKE_OK: one upload accepted; now ask the agent to read "
        f"{REMOTE_PATH}",
        file=output,
    )


def main(argv: Sequence[str] | None = None) -> int:
    del argv
    os.umask(0o077)
    env_file = Path(
        os.environ.get(
            "ENV_FILE",
            str(Path(__file__).resolve().parent.parent / ".env"),
        )
    )
    try:
        run(env_file)
    except KeyboardInterrupt:
        print(
            "SPIKE_FAIL: interrupted; upload outcome is unknown; no retry attempted",
            file=sys.stderr,
        )
        return 130
    except SpikeError as exc:
        print(f"SPIKE_FAIL: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # never print values or tracebacks
        print(f"SPIKE_FAIL: unexpected failure ({type(exc).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
