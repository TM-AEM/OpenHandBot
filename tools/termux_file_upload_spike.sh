#!/usr/bin/env bash
# OHB2-FILE-SENDING-P0 — Phase 0 Agent Server upload spike.
#
# Runs on Android Termux. Reads credentials from .env, never prints them, and
# performs exactly one upload attempt (no automatic retry).
#
# Required .env variables:
#   OPENHANDS_API_KEY
#   OPENHANDS_AGENT_HOST_SUFFIXES   (for example: .prod-runtime.all-hands.dev)
#   SPIKE_CONVERSATION_ID
# Optional:
#   OPENHANDS_BASE_URL              (default: https://app.all-hands.dev)
#
# Usage:
#   bash tools/termux_file_upload_spike.sh
#   ENV_FILE=/path/to/.env bash tools/termux_file_upload_spike.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${ENV_FILE:-$SCRIPT_DIR/../.env}"

CLOUD_RESPONSE=""
UPLOAD_RESPONSE=""
TEST_FILE=""
URL_META=""

cleanup() {
    for path in "$CLOUD_RESPONSE" "$UPLOAD_RESPONSE" "$TEST_FILE" "$URL_META"; do
        if [ -n "$path" ] && [ -f "$path" ]; then
            rm -f -- "$path"
        fi
    done
}
trap cleanup EXIT

fail() {
    printf 'SPIKE_FAIL: %s\n' "$1" >&2
    exit 1
}

[ -f "$ENV_FILE" ] || fail "missing .env file (set ENV_FILE to its path)"
# shellcheck disable=SC1090
set -a
. "$ENV_FILE"
set +a

[ -n "${OPENHANDS_API_KEY:-}" ] || fail "OPENHANDS_API_KEY is not set in .env"
[ -n "${OPENHANDS_AGENT_HOST_SUFFIXES:-}" ] || fail "OPENHANDS_AGENT_HOST_SUFFIXES is not set in .env"
[ -n "${SPIKE_CONVERSATION_ID:-}" ] || fail "SPIKE_CONVERSATION_ID is not set in .env"
command -v curl >/dev/null 2>&1 || fail "curl is not installed (pkg install curl)"
command -v python3 >/dev/null 2>&1 || fail "python3 is not installed (pkg install python)"

BASE_URL="${OPENHANDS_BASE_URL:-https://app.all-hands.dev}"
BASE_URL="${BASE_URL%/}"
CONVERSATION_ID="$SPIKE_CONVERSATION_ID"

case "$CONVERSATION_ID" in
    *[!A-Za-z0-9._:-]*|'') fail "SPIKE_CONVERSATION_ID has an invalid format" ;;
esac

CLOUD_RESPONSE="$(mktemp)"
UPLOAD_RESPONSE="$(mktemp)"
TEST_FILE="$(mktemp)"
URL_META="$(mktemp)"
chmod 600 "$CLOUD_RESPONSE" "$UPLOAD_RESPONSE" "$TEST_FILE" "$URL_META"

# 1) Fetch conversation metadata. The response contains the session key, so it
#    is written to a private temp file and never printed.
CLOUD_URL="$BASE_URL/api/v1/app-conversations?ids=$CONVERSATION_ID"
CLOUD_HTTP="$(
    curl -sS --max-redirs 0 --connect-timeout 15 --max-time 30 \
        -o "$CLOUD_RESPONSE" -w '%{http_code}' \
        -H "Authorization: Bearer ${OPENHANDS_API_KEY}" \
        "$CLOUD_URL"
)" || fail "Cloud API request failed"

[ "$CLOUD_HTTP" = "200" ] || fail "Cloud API returned HTTP $CLOUD_HTTP"

python3 - "$CLOUD_RESPONSE" > "$URL_META" <<'PY' || fail "Cloud API response validation failed"
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
except Exception:
    raise SystemExit(1)

if isinstance(data, list):
    items = data
elif isinstance(data, dict) and isinstance(data.get("items"), list):
    items = data["items"]
else:
    raise SystemExit(1)

if not items or not isinstance(items[0], dict):
    raise SystemExit(1)

item = items[0]
url = item.get("conversation_url")
key = item.get("session_api_key")
if not isinstance(url, str) or not isinstance(key, str) or not url or not key:
    raise SystemExit(1)

# The values are passed back as two lines; the caller keeps them in memory.
print(url)
print(key)
PY

CONVERSATION_URL="$(sed -n '1p' "$URL_META")"
SESSION_API_KEY="$(sed -n '2p' "$URL_META")"
[ -n "$CONVERSATION_URL" ] || fail "conversation_url is missing"
[ -n "$SESSION_API_KEY" ] || fail "session_api_key is missing"

# 2) Validate HTTPS, hostname suffix, and derive the Agent Server base.
#    Only the safe base and hostname are written to the temp metadata file.
python3 - "$CONVERSATION_URL" "$OPENHANDS_AGENT_HOST_SUFFIXES" > "$URL_META" <<'PY' || fail "Agent Server URL validation failed"
import sys
from urllib.parse import urlsplit

url = sys.argv[1].strip()
raw_suffixes = sys.argv[2].split(",")
suffixes = [s.strip().lower() for s in raw_suffixes if s.strip()]
if not suffixes:
    raise SystemExit(1)
for suffix in suffixes:
    if not suffix.startswith(".") or suffix == ".":
        raise SystemExit(1)

parts = urlsplit(url)
if parts.scheme != "https":
    raise SystemExit(1)
if parts.username or parts.password or parts.query or parts.fragment:
    raise SystemExit(1)
if parts.port not in (None, 443):
    raise SystemExit(1)

host = (parts.hostname or "").lower()
if not host or not any(host.endswith(s) and host != s.lstrip(".") for s in suffixes):
    raise SystemExit(1)

marker = "/api/conversations/"
index = url.find(marker)
if index <= len("https://"):
    raise SystemExit(1)
base = url[:index].rstrip("/")
if not base.startswith("https://"):
    raise SystemExit(1)

print(base)
print(host)
PY

AGENT_BASE="$(sed -n '1p' "$URL_META")"
AGENT_HOST="$(sed -n '2p' "$URL_META")"
[ -n "$AGENT_BASE" ] || fail "Agent Server base is missing"
[ -n "$AGENT_HOST" ] || fail "Agent Server hostname is missing"

# 3) One harmless upload attempt. No retry, no redirects, and the Cloud
#    Authorization header is deliberately not sent to Agent Server.
printf 'OpenHandBot Termux upload spike\ncreated_at=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$TEST_FILE"
LOCAL_SIZE="$(wc -c < "$TEST_FILE" | tr -d ' ')"
UPLOAD_URL="$AGENT_BASE/api/file/upload?path=%2Fworkspace%2Fuploads%2Fspike%2Ftest.txt"

UPLOAD_HTTP="$(
    curl -sS --max-redirs 0 --connect-timeout 15 --max-time 60 \
        -o "$UPLOAD_RESPONSE" -w '%{http_code}' \
        -X POST \
        -H "X-Session-API-Key: ${SESSION_API_KEY}" \
        -F "file=@${TEST_FILE};type=text/plain" \
        "$UPLOAD_URL"
)" || fail "upload request failed; no retry attempted"

case "$UPLOAD_HTTP" in
    2??) ;;
    *) fail "upload returned HTTP $UPLOAD_HTTP" ;;
esac

REMOTE_SIZE="$(
    python3 - "$UPLOAD_RESPONSE" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
except Exception:
    raise SystemExit(1)
if not isinstance(data, dict):
    raise SystemExit(1)
value = data.get("file_size")
if isinstance(value, bool) or not isinstance(value, int):
    raise SystemExit(1)
print(value)
PY
)" || fail "response validation failed (file_size missing or invalid)"

[ "$REMOTE_SIZE" = "$LOCAL_SIZE" ] || fail "response validation failed (file_size mismatch)"

printf 'upload_http_status=%s\n' "$UPLOAD_HTTP"
printf 'response_validation=file_size matches (%s bytes)\n' "$REMOTE_SIZE"
printf 'agent_server_hostname=%s\n' "$AGENT_HOST"
printf 'SPIKE_OK: one upload accepted; now ask the agent to read /workspace/uploads/spike/test.txt\n'
