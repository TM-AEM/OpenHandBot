"""Owner-controlled polling lifecycle reset for token rotation/reinitialization.

This is the exact executable path documented in `docs/OPERATIONS_RUNBOOK.md`.
The default reset is non-destructive: old processed/failure/resolution rows stay
visible and lifecycle-scoped. `--clear-seen` is accepted only with
`--confirm-token-change` and a verifiable SHA-256 difference between the stored
token fingerprint and the current `TELEGRAM_BOT_TOKEN` environment value. The
tool never prints the token.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from bot import outbox  # noqa: E402
from bot.db import Database  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Reset the local Telegram polling lifecycle (owner action)."
    )
    parser.add_argument(
        "--db",
        default=os.environ.get("DB_PATH") or "bot_state.sqlite3",
        help="SQLite database path (default: DB_PATH or bot_state.sqlite3)",
    )
    parser.add_argument(
        "--reason",
        default="token_rotation",
        help="Short audit reason; never include tokens or secrets",
    )
    parser.add_argument(
        "--clear-seen",
        action="store_true",
        help=(
            "Delete old processed/failure/resolution rows. Requires "
            "--confirm-token-change and a verifiable token fingerprint change; "
            "never for same-token reinitialization."
        ),
    )
    parser.add_argument(
        "--confirm-token-change",
        action="store_true",
        help="Explicit confirmation that the bot token was really changed.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    path = Path(args.db).expanduser()
    if not path.exists():
        print(f"error: database not found: {path}", file=sys.stderr)
        return 2
    db = Database(str(path))
    try:
        before = db.get_polling_lifecycle()
        token_before = None
        token_after = None
        if args.clear_seen:
            if not args.confirm_token_change:
                print(
                    "error: --clear-seen requires --confirm-token-change; nothing deleted",
                    file=sys.stderr,
                )
                return 2
            current_token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
            if not current_token:
                print(
                    "error: TELEGRAM_BOT_TOKEN is required to verify the token change; "
                    "nothing deleted",
                    file=sys.stderr,
                )
                return 2
            token_before = db.get_token_fingerprint()
            token_after = Database.fingerprint_token(current_token)
            if not token_before:
                print(
                    "error: no stored token fingerprint; cannot verify a token change; "
                    "nothing deleted",
                    file=sys.stderr,
                )
                return 2
            if token_before == token_after:
                print(
                    "error: stored and current token fingerprints are identical; "
                    "same-token --clear-seen is refused; nothing deleted",
                    file=sys.stderr,
                )
                return 2
        reset = db.reset_polling_lifecycle(
            outbox.now_iso(),
            force=True,
            reason=args.reason,
            clear_seen=args.clear_seen,
            confirm_token_change=args.confirm_token_change,
            token_fingerprint_before=token_before,
            token_fingerprint_after=token_after,
            evidence="clear-seen verified by token fingerprint change"
            if args.clear_seen
            else "non-destructive operator reset",
        )
        if reset:
            # The tool must run while the bot is stopped; an old lease would otherwise
            # block the next process until its TTL expires.
            db.clear_polling_lease()
        print(
            json.dumps(
                {
                    "reset": reset,
                    "lifecycle_before": before,
                    "lifecycle_after": db.get_polling_lifecycle(),
                    "acknowledgment_boundary": db.get_acknowledgment_boundary(),
                    "started_at": db.get_polling_lifecycle_started_at(),
                    "token_change_verified": bool(
                        args.clear_seen and token_before and token_after
                        and token_before != token_after
                    ),
                },
                ensure_ascii=False,
            )
        )
        return 0 if reset else 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
