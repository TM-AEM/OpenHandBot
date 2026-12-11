"""OHB2-09-BATCH-C (FC3): حزمة تنفيذ بطارية الطفرات (mutation battery harness).

**ليست** ملف اختبار (الاسم بيبدأ بـ `_` فـ pytest ما بيجمعهوش). بتُشغَّل يدويًا:

    .venv/bin/python tests/_mutation_harness.py --all --outdir docs/reviews/evidence/batch-c

لكل طفرة: تنسخ الملف الأصلي لمكان آمن خارج المستودع (`/tmp`)، تطبّق تعديلاً **واحدًا
محدّدًا**، تشغّل الاختبارات اللي المفروض تكشفه، تسجّل النتيجة، ترجّع الملف الأصلي
بايت-بايت، وتتأكّد من التطابق. مفيش أي أوامر git (لا checkout/reset/stash) ولا أي
نشر. الطفرات مالهاش أي علاقة بمسارات محمية.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / ".venv" / "bin" / "python")

# كل طفرة: id + الملف + النص الأصلي + النص المبدَّل + كاشف (pytest nodes أو node files).
MUTATIONS: list[dict] = [
    {
        "id": "M1",
        "target": "Bypass conversation-owner comparison",
        "file": "bot/files.py",
        "old": (
            "    if not isinstance(created_by, str) or created_by != owner:\n"
            "        return None, FileStatus.UNAUTHORIZED, None"
        ),
        "new": (
            "    if False:  # M1 mutation: owner comparison bypassed\n"
            "        return None, FileStatus.UNAUTHORIZED, None"
        ),
        "detect": ["pytest",
                   "tests/test_files_service.py::test_list_files_denies_other_owner"],
    },
    {
        "id": "M2",
        "target": "Weaken conversation-ID shape validation (bot layer)",
        "file": "bot/files.py",
        "old": (
            "def is_valid_conversation_id(value: str | None) -> bool:\n"
            '    """هل المعرّف آمن للاستخدام في مسار الـ URL؟ (بدون مسافات/سلاش/اجتياز)."""\n'
            "    return isinstance(value, str) and bool(_ID_RE.match(value))"
        ),
        "new": (
            "def is_valid_conversation_id(value: str | None) -> bool:\n"
            '    """M2 mutation: weak shape check (no spaces, bounded length only)."""\n'
            "    return isinstance(value, str) and bool(value) and len(value) <= 200 and ' ' not in value"
        ),
        "detect": ["pytest",
                   "tests/test_files_service.py::test_invalid_conversation_ids",
                   "tests/test_files_service.py::test_valid_conversation_ids"],
    },
    {
        "id": "M3",
        "target": "Allow NaN or Infinity in cost numbers (bot layer)",
        "file": "bot/messages.py",
        "old": ("    if isinstance(value, float) and not math.isfinite(value):\n"
                "        return None"),
        "new": ("    if False:  # M3 mutation: NaN/Infinity allowed\n"
                "        return None"),
        "detect": ["pytest",
                   "tests/test_a2_cost_numeric.py::test_finite_number_rejects_non_finite_and_non_numbers",
                   "tests/test_a2_cost_numeric.py::test_format_cost_bad_cost_prints_no_number"],
    },
    {
        "id": "M5",
        "target": "Remove finite-number validation from message data (Telegram cost)",
        "file": "bot/messages.py",
        "old": ("    if isinstance(value, bool) or not isinstance(value, (int, float)):\n"
                "        return None"),
        "new": ("    if not isinstance(value, (int, float)):  # M5 mutation: bool allowed in messages\n"
                "        return None"),
        "detect": ["pytest",
                   "tests/test_messages.py::test_format_cost_no_currency_and_rejects_non_finite"],
    },
    {
        "id": "M11",
        "target": "Weaken file allowlist or path validation",
        "file": "bot/files.py",
        "old": (
            "def is_safe_workspace_path(path: str | None) -> bool:\n"
            '    """مسار نسبي آمن داخل مساحة العمل؟\n'
            "\n"
            "    بيرفض: الفاضي، المطلق، الشرطة العكسية، أي محرف تحكّم (بما فيه NUL)، أي مقطع\n"
            "    فاضي/`.`/`..`، وأي مسار ما بيساويش صورته المطبّعة (نمنع `a/../b` وأمثاله).\n"
            '    """\n'
            "    if not isinstance(path, str) or not path or len(path) > MAX_PATH_LEN:\n"
            "        return False\n"
            '    if path.startswith("/"):\n'
            "        return False\n"
            '    if "\\\\" in path:\n'
            "        return False\n"
            '    if any(ord(ch) < 0x20 or ch == "\\x7f" for ch in path):\n'
            "        return False\n"
            '    parts = path.split("/")\n'
            '    if any(part in ("", ".", "..") for part in parts):\n'
            "        return False\n"
            "    if posixpath.normpath(path) != path:\n"
            "        return False\n"
            "    return True"
        ),
        "new": (
            "def is_safe_workspace_path(path: str | None) -> bool:\n"
            '    """M11 mutation: weakened path validation (only rejects absolute/empty)."""\n'
            "    if not isinstance(path, str) or not path:\n"
            "        return False\n"
            '    return not path.startswith("/")'
        ),
        "detect": ["pytest",
                   "tests/test_files_service.py::test_unsafe_paths",
                   "tests/test_files_service.py::test_read_preview_rejects_traversal_before_fetch"],
    },
    {
        "id": "M12",
        "target": "Weaken outbox compare-and-set transition protection",
        "file": "bot/db.py",
        "old": (
            '            f"WHERE id=? AND status IN ({placeholders})",\n'
            "            (new_status, error, now, outbox_id, *allowed),"
        ),
        "new": (
            '            f"WHERE id=?",  # M12 mutation: status guard removed\n'
            "            (new_status, error, now, outbox_id),"
        ),
        "detect": ["pytest",
                   "tests/test_outbox_concurrency_28c.py::test_set_outbox_status_if_in_cannot_resurrect_discarded",
                   "tests/test_outbox_concurrency_28c.py::test_two_outbox_workers_cannot_send_same_record_twice"],
    },
    {
        "id": "M13",
        "target": "Break identity-cache isolation or lifecycle",
        "file": "bot/handlers.py",
        "old": "    if entry is not None and entry[0] is client:",
        "new": "    if entry is not None:  # M13 mutation: cache not scoped per client",
        "detect": ["pytest",
                   "tests/test_a2_owner_cache.py::test_identity_cache_rebuilds_when_client_object_changes"],
    },
    {
        "id": "M14",
        "target": "Leak detailed upstream errors to the caller",
        "file": "bot/errors.py",
        "old": "    detail = redact((detail or \"\").strip())",
        "new": "    detail = (detail or \"\").strip()  # M14 mutation: no redaction of upstream detail",
        "detect": ["pytest",
                   "tests/test_4b.py::test_describe_status_redacts_upstream_detail"],
    },
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_detector(detect: list[str]) -> tuple[str, int, str]:
    if detect[0] == "pytest":
        cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", *detect[1:]]
    else:  # node
        cmd = ["node", "--test", *detect[1:]]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    return " ".join(cmd), proc.returncode, (proc.stdout + proc.stderr)


def run_one(m: dict, backup_dir: Path, outdir: Path) -> dict:
    path = ROOT / m["file"]
    original = path.read_bytes()
    orig_sha = hashlib.sha256(original).hexdigest()
    backup = backup_dir / f"{m['id']}_{path.name}"
    backup.write_bytes(original)

    text = original.decode("utf-8")
    count = text.count(m["old"])
    record = {"id": m["id"], "target": m["target"], "file": m["file"],
              "occurrences": count, "orig_sha": orig_sha}
    if count != 1:
        record.update({"classification": "BLOCKED",
                       "note": f"target text appears {count} times (need exactly 1)"})
        return record

    try:
        path.write_text(text.replace(m["old"], m["new"]), encoding="utf-8")
        mut_sha = _sha(path)
        cmd, code, out = _run_detector(m["detect"])
        record.update({"mut_sha": mut_sha, "detect_cmd": cmd, "exit_code": code,
                       "detected": code != 0,
                       "classification": "CAUGHT" if code != 0 else "MISSED"})
        # احفظ آخر أسطر المخرَج كدليل.
        (outdir / f"fc3-{m['id'].replace('-', '')}-detector.txt").write_text(
            f"$ {cmd}\nexit={code}\n\n{out[-4000:]}", encoding="utf-8")
    finally:
        path.write_bytes(original)
        restored_sha = _sha(path)
        record["restore_sha"] = restored_sha
        record["restore_ok"] = restored_sha == orig_sha
        if not record["restore_ok"]:
            record["classification"] = "BLOCKED"
    return record


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--id", default=None)
    ap.add_argument("--outdir", default="docs/reviews/evidence/batch-c")
    args = ap.parse_args()

    outdir = ROOT / args.outdir
    outdir.mkdir(parents=True, exist_ok=True)
    backup_dir = Path(tempfile.mkdtemp(prefix="fc3_mut_"))

    if args.id:
        selected = [m for m in MUTATIONS if m["id"] == args.id]
    elif args.all:
        selected = MUTATIONS
    else:
        print("use --all or --id <ID>", file=sys.stderr)
        return 2

    results = [run_one(m, backup_dir, outdir) for m in selected]
    for r in results:
        print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
