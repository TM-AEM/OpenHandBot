#!/usr/bin/env bash
# OHB2-FILE-SENDING-P0 Phase 0 launcher.
#
# The parser and URL validation live in termux_file_upload_spike.py. This
# launcher never sources .env and never handles credentials itself.

set -euo pipefail
umask 077

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
    printf 'SPIKE_FAIL: python3 is not installed (pkg install python)\n' >&2
    exit 1
fi

exec python3 "$SCRIPT_DIR/termux_file_upload_spike.py" "$@"
