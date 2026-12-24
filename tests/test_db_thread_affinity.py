"""WP-2 (OHB2-QW-P3) — static guard: no database work inside thread-offload targets.

OpenHandBot keeps exactly one authoritative SQLite connection owned by the
event-loop thread (``check_same_thread=False`` but single-owner by discipline).
A ``Database`` call that runs on an anyio worker thread would break
that ownership invariant. This module scans the production runtime (``bot/`` and
``main.py``) with the AST and fails if an offload target reaches the database.

Offload patterns recognised (conservative):
  * ``to_thread.run_sync(...)`` / ``anyio.to_thread.run_sync(...)``
  * ``run_in_threadpool(...)`` (framework threadpool)
  * ``asyncio.to_thread(...)`` / a bare ``to_thread(...)``

Callable resolution (bounded):
  * ``functools.partial(fn, ...)`` -> ``fn``
  * ``self.method`` -> the method definition in the enclosing class
  * a bare ``name`` -> a uniquely named function/method in the same module
  * ``lambda: ...`` -> the lambda body
  * transitive: a resolved function's body is followed into further resolved
    repo calls (depth-limited and cycle-safe)

Known static-analysis limitations (documented, not hidden):
  * dynamic aliases assigned at runtime (``fn = self._db.method``) are not
    resolved; such a target is reported as *unresolved* so a human must make a
    conscious allowlist decision instead of the guard silently passing;
  * ``getattr(obj, name)`` dispatch, decorators that wrap the callable, and
    callables imported from another module are not followed;
  * ``loop.run_in_executor`` and ``ThreadPoolExecutor.submit`` are not matched;
  * ``self._attachment_store`` is classified per owning class: a direct
    ``Database`` port in ``AttachmentReaper`` (``db: AttachmentStore``) but a
    ``StagingStore`` file-I/O wrapper in ``OutboxWorker``. Classification is
    derived from ``__init__`` parameter annotations where declared, pinned
    by a verified registry for production wiring, and an unverified class
    using that attribute name is treated conservatively as a direct holder;
  * a database reached through an attribute not in ``DB_HOLDER_ATTRS`` (for
    example ``self._store._db``) is not detected;
  * this guard proves the *code shape* only. Runtime proof that SQLite stays on
    the event-loop thread lives in ``tests/test_reaper_thread_affinity.py``.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_SOURCES = [*sorted((REPO_ROOT / "bot").rglob("*.py")), REPO_ROOT / "main.py"]

# Names that hold the single SQLite connection / ``Database`` instance.
# Every name here is an *unambiguous* direct holder across the codebase:
# legacy names plus the renamed SOLID R1 port holders ``StagingStore``'s
# ``_staging_db`` (``db: AttachmentStagingStore``) and ``AttachmentService``'s
# ``_intake_store`` (``db: AttachmentIntakeStore``) in bot/attachments.py.
DB_HOLDER_ATTRS = frozenset(
    {
        "_db",
        "db",
        "_database",
        "database",
        "_conn",
        "conn",
        "_connection",
        "connection",
        "_staging_db",
        "_intake_store",
    }
)
DB_HOLDER_NAMES = frozenset({"db", "database", "conn", "connection"})

# ``_attachment_store`` is deliberately absent from DB_HOLDER_ATTRS: the same
# attribute name carries two different ownership roles —
#   * ``AttachmentReaper._attachment_store`` holds the ``Database`` itself
#     through the ``AttachmentStore`` port (direct holder);
#   * ``OutboxWorker._attachment_store`` holds a ``StagingStore`` — a
#     file-I/O wrapper whose ``read()`` surface (the ``StagedAttachmentReader``
#     protocol the outbox actually consumes) never touches SQLite.
# Classification is therefore per owning class (see ``_Index`` below and the
# production-wiring consistency test). For a class with no verified evidence,
# the name stays conservatively treated as a direct holder.
AMBIGUOUS_HOLDER_ATTRS = frozenset({"_attachment_store"})

# Parameter annotations that mark ``self.<attr> = <param>`` as a direct
# Database-port holder, and the production staging-wrapper type.
DIRECT_DB_PORT_TYPES = frozenset(
    {"Database", "AttachmentStore", "AttachmentStagingStore", "AttachmentIntakeStore"}
)
STAGING_WRAPPER_TYPES = frozenset({"StagingStore"})

# Verified against the production wiring (pinned by
# test_holder_classification_matches_production_wiring): do not edit these
# without re-verifying bot/attachments.py, bot/outbox.py and bot/app.py.
VERIFIED_DIRECT_HOLDERS = frozenset(
    {
        ("StagingStore", "_staging_db"),
        ("AttachmentService", "_intake_store"),
        ("AttachmentReaper", "_attachment_store"),
    }
)
VERIFIED_WRAPPER_HOLDERS = frozenset(
    {
        # bot/app.py constructs one StagingStore and hands it to both the
        # handlers and OutboxWorker(attachment_store=...); OutboxWorker only
        # forwards it as a StagedAttachmentReader (file reads on the loop
        # thread). It is NOT a Database holder.
        ("OutboxWorker", "_attachment_store"),
    }
)
SQLITE_MODULE = "sqlite3"

OFFLOAD_ATTRS = frozenset({"run_sync", "run_in_threadpool", "to_thread"})
OFFLOAD_BARE_NAMES = frozenset({"run_in_threadpool", "to_thread"})

# Offload targets that are not repo code and are known-safe stdlib primitives.
# Keep this list exact: any new external target must be reviewed and added here.
KNOWN_EXTERNAL_OFFLOAD_TARGETS = frozenset(
    {
        "self._sync_lock.acquire",  # threading.Lock.acquire (bot/attachments.py)
        "_done.wait",  # threading.Event.wait (bot/attachments.py)
        "agent_files.discover_agent_access",  # DNS resolution in bot/outbox.py
    }
)

MAX_DEPTH = 12


@dataclass(frozen=True)
class OffloadSite:
    relpath: str
    lineno: int
    enclosing: str
    kind: str  # "repo" | "external" | "unresolved"
    label: str
    touches_db: bool


def _annotation_type_names(ann: ast.AST | None) -> set[str]:
    """Type names mentioned by an annotation (handles strings/unions)."""
    if ann is None:
        return set()
    names: set[str] = set()
    for node in ast.walk(ann):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", node.value))
    return names


class _Index:
    """Maps callables by name/class and records each function's owning class."""

    def __init__(self, tree: ast.AST) -> None:
        self.funcs: dict[str, list[ast.AST]] = {}
        self.methods: dict[tuple[str, str], list[ast.AST]] = {}
        self.owning_class: dict[int, str | None] = {}
        # Per-class Database-holder classification for ambiguous attribute
        # names (see AMBIGUOUS_HOLDER_ATTRS): derived from __init__ parameter
        # annotations, then reconciled with the verified production registry.
        self.direct_holders: dict[str, frozenset[str]] = {}
        self.wrapper_holders: dict[str, frozenset[str]] = {}
        self._walk(tree, None)

    def _walk(self, node: ast.AST, cls: str | None) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                self._walk_class(child)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.owning_class[id(child)] = cls
                self.funcs.setdefault(child.name, []).append(child)
                self._walk(child, cls)
            else:
                self._walk(child, cls)

    def _walk_class(self, node: ast.ClassDef) -> None:
        self._derive_holders(node)
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.owning_class[id(item)] = node.name
                self.methods.setdefault((node.name, item.name), []).append(item)
                self.funcs.setdefault(item.name, []).append(item)
                self._walk(item, node.name)
            else:
                self._walk(item, node.name)

    def _derive_holders(self, node: ast.ClassDef) -> None:
        """Classify ``self.<attr> = <param>`` assignments from ``__init__``.

        A parameter annotated with a Database-port type makes the attribute a
        direct holder for this class; one annotated with the staging-wrapper
        type makes it a file-I/O wrapper. The verified production registry
        then wins over derivation (``OutboxWorker``'s parameter is
        unannotated in production, so derivation alone cannot classify it).
        """
        direct: set[str] = set()
        wrapper: set[str] = set()
        for item in node.body:
            if not (
                isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name == "__init__"
            ):
                continue
            ann_by_param = {
                arg.arg: _annotation_type_names(arg.annotation)
                for arg in (*item.args.posonlyargs, *item.args.args, *item.args.kwonlyargs)
                if arg.annotation is not None
            }
            for stmt in ast.walk(item):
                targets: list[ast.AST] = []
                value: ast.AST | None = None
                if isinstance(stmt, ast.Assign):
                    targets, value = list(stmt.targets), stmt.value
                elif isinstance(stmt, ast.AnnAssign):
                    targets, value = [stmt.target], stmt.value
                if not (isinstance(value, ast.Name) and value.id in ann_by_param):
                    continue
                ann_names = ann_by_param[value.id]
                for target in targets:
                    if not (
                        isinstance(target, ast.Attribute)
                        and isinstance(target.value, ast.Name)
                        and target.value.id == "self"
                    ):
                        continue
                    if ann_names & DIRECT_DB_PORT_TYPES:
                        direct.add(target.attr)
                    elif ann_names & STAGING_WRAPPER_TYPES:
                        wrapper.add(target.attr)
        for cls_name, attr in VERIFIED_DIRECT_HOLDERS:
            if cls_name == node.name:
                direct.add(attr)
        for cls_name, attr in VERIFIED_WRAPPER_HOLDERS:
            if cls_name == node.name:
                wrapper.add(attr)
                direct.discard(attr)
        self.direct_holders[node.name] = frozenset(direct)
        self.wrapper_holders[node.name] = frozenset(wrapper)

    def method(self, cls: str | None, name: str) -> list[ast.AST]:
        return self.methods.get((cls, name), [])

    def func(self, name: str) -> list[ast.AST]:
        return self.funcs.get(name, [])


def _render(node: ast.AST | None) -> str:
    if node is None:
        return "<missing>"
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - defensive against exotic nodes
        return type(node).__name__


def _chain_has_name(node: ast.AST, name: str) -> bool:
    while isinstance(node, ast.Attribute):
        if node.attr == name:
            return True
        node = node.value
    return isinstance(node, ast.Name) and node.id == name


def _is_offload(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in OFFLOAD_BARE_NAMES
    if isinstance(func, ast.Attribute):
        if func.attr in {"run_in_threadpool", "to_thread"}:
            return True
        if func.attr == "run_sync":
            return _chain_has_name(func.value, "to_thread")
    return False


def _is_db_holder_attr(idx: _Index, cls: str | None, attr: str) -> bool:
    """True if ``self.<attr>`` in class ``cls`` is a direct Database holder.

    Resolution order: unambiguous global names are always direct; a verified
    (or annotation-derived) staging wrapper is never direct; a verified or
    annotation-derived direct port holder is direct; an ambiguous name in an
    unverified class stays conservatively direct.
    """
    if attr in DB_HOLDER_ATTRS:
        return True
    if cls is not None:
        if (cls, attr) in VERIFIED_WRAPPER_HOLDERS or attr in idx.wrapper_holders.get(
            cls, frozenset()
        ):
            return False
        if attr in idx.direct_holders.get(cls, frozenset()):
            return True
    return attr in AMBIGUOUS_HOLDER_ATTRS


def _expr_touches_db(expr: ast.AST | None, idx: _Index, cls: str | None) -> bool:
    """True if the expression itself references a DB holder (e.g. ``db.x``)."""
    if expr is None:
        return False
    for node in ast.walk(expr):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "self" and _is_db_holder_attr(idx, cls, node.attr):
                return True
            if node.value.id in DB_HOLDER_NAMES:
                return True
        elif isinstance(node, ast.Name) and node.id == SQLITE_MODULE:
            return True
    return False


def _body_touches_db(
    node: ast.AST, idx: _Index, cls: str | None, seen: frozenset[int], depth: int
) -> bool:
    """Transitively check a resolved repo callable body for DB access."""
    if depth > MAX_DEPTH or id(node) in seen:
        return False
    seen = seen | {id(node)}
    for child in ast.walk(node):
        if _expr_touches_db(child, idx, cls):
            return True
        if isinstance(child, ast.Call):
            func = child.func
            if (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id == "self"
            ):
                for method in idx.method(cls, func.attr):
                    owner = idx.owning_class.get(id(method), cls)
                    if _body_touches_db(method, idx, owner, seen, depth + 1):
                        return True
            elif isinstance(func, ast.Name):
                for target in idx.func(func.id):
                    owner = idx.owning_class.get(id(target))
                    if _body_touches_db(target, idx, owner, seen, depth + 1):
                        return True
    return False


def _classify(
    arg: ast.AST | None, idx: _Index, cls: str | None
) -> tuple[str, str | ast.AST]:
    if isinstance(arg, ast.Call):
        func = arg.func
        name = (
            func.attr
            if isinstance(func, ast.Attribute)
            else func.id
            if isinstance(func, ast.Name)
            else ""
        )
        if name == "partial" and arg.args:
            return _classify(arg.args[0], idx, cls)
        return ("unresolved", _render(arg))
    if isinstance(arg, ast.Lambda):
        return ("repo", arg)
    if isinstance(arg, ast.Attribute):
        if isinstance(arg.value, ast.Name) and arg.value.id == "self":
            methods = idx.method(cls, arg.attr)
            if len(methods) == 1:
                return ("repo", methods[0])
            return ("unresolved", _render(arg))
        return ("external", _render(arg))
    if isinstance(arg, ast.Name):
        funcs = idx.func(arg.id)
        if len(funcs) == 1:
            return ("repo", funcs[0])
        return ("unresolved", _render(arg))
    return ("unresolved", _render(arg))


def _enclosing_function(tree: ast.AST, lineno: int) -> ast.AST | None:
    best: ast.AST | None = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = node.end_lineno or node.lineno
            if node.lineno <= lineno <= end:
                if best is None or node.lineno > best.lineno:  # type: ignore[attr-defined]
                    best = node
    return best


def scan_source(source: str, relpath: str = "<synthetic>") -> list[OffloadSite]:
    tree = ast.parse(source)
    idx = _Index(tree)
    sites: list[OffloadSite] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _is_offload(node)):
            continue
        enclosing = _enclosing_function(tree, node.lineno)
        cls = idx.owning_class.get(id(enclosing)) if enclosing is not None else None
        arg = node.args[0] if node.args else None
        kind, target = _classify(arg, idx, cls)
        touches = _expr_touches_db(arg, idx, cls)
        if not touches and kind == "repo":
            touches = _body_touches_db(target, idx, cls, frozenset(), 0)
        sites.append(
            OffloadSite(
                relpath=relpath,
                lineno=node.lineno,
                enclosing=enclosing.name if enclosing is not None else "<module>",
                kind=kind,
                label=target if kind != "repo" else getattr(target, "name", "<lambda>"),
                touches_db=touches,
            )
        )
    return sites


def scan_file(path: Path) -> list[OffloadSite]:
    relpath = path.relative_to(REPO_ROOT).as_posix()
    return scan_source(path.read_text(encoding="utf-8"), relpath)


def all_runtime_sites() -> list[OffloadSite]:
    sites: list[OffloadSite] = []
    for path in RUNTIME_SOURCES:
        sites.extend(scan_file(path))
    return sites


EXPECTED_RUNTIME_OFFLOAD_SITES = frozenset(
    {
        ("bot/attachments.py", "cancellation_guard", "external", "self._sync_lock.acquire"),
        ("bot/attachments.py", "store_async", "repo", "_worker"),
        ("bot/attachments.py", "store_async", "external", "_done.wait"),
        ("bot/attachments.py", "sweep_async", "repo", "_sweep_fs_tail"),
        ("bot/handlers.py", "_download_attachment_chunks", "repo", "_read_local_capped"),
        ("bot/agent_files.py", "_upload_file_impl", "repo", "resolve_public_addresses"),
        ("bot/outbox.py", "_upload_attachment_batch", "external", "agent_files.discover_agent_access"),
    }
)


def test_audit_covers_every_runtime_offload_site() -> None:
    """The audit must see exactly the known offload sites (drift is a failure)."""
    found = {(s.relpath, s.enclosing, s.kind, s.label) for s in all_runtime_sites()}
    assert found == EXPECTED_RUNTIME_OFFLOAD_SITES, (
        "offload inventory drifted:\n"
        f"  missing={sorted(EXPECTED_RUNTIME_OFFLOAD_SITES - found)}\n"
        f"  unexpected={sorted(found - EXPECTED_RUNTIME_OFFLOAD_SITES)}"
    )


def test_no_offload_target_touches_database() -> None:
    """Core guard: no database work may be moved to a worker thread."""
    offenders = [s for s in all_runtime_sites() if s.touches_db]
    assert not offenders, (
        "database work offloaded to a worker thread "
        "(violates single-owner SQLite):\n"
        + "\n".join(
            f"  {s.relpath}:{s.lineno} {s.enclosing} -> {s.label}" for s in offenders
        )
    )


def test_external_offload_targets_are_exactly_allowlisted() -> None:
    external = {s.label for s in all_runtime_sites() if s.kind == "external"}
    assert external == set(KNOWN_EXTERNAL_OFFLOAD_TARGETS), (
        "external offload targets changed; review and update the allowlist "
        f"deliberately. found={sorted(external)}"
    )


def test_no_unresolved_offload_targets() -> None:
    """An unresolvable target must be reviewed, never silently trusted."""
    unresolved = [s for s in all_runtime_sites() if s.kind == "unresolved"]
    assert not unresolved, "unresolved offload targets:\n" + "\n".join(
        f"  {s.relpath}:{s.lineno} {s.enclosing} -> {s.label}" for s in unresolved
    )


def test_reaper_filesystem_tail_is_resolved_and_db_free() -> None:
    sites = [s for s in all_runtime_sites() if s.label == "_sweep_fs_tail"]
    assert len(sites) == 1, sites
    assert sites[0].kind == "repo"
    assert sites[0].touches_db is False


UNSAFE_SNIPPETS = {
    "lambda_direct": """
from anyio import to_thread

async def run(self):
    await to_thread.run_sync(lambda: self._db.list_all_attachment_items())
""",
    "nested_worker": """
from anyio import to_thread

class S:
    async def run(self):
        def _worker():
            self._db.mark_attachment_item_reaped("i1")
        await to_thread.run_sync(_worker)
""",
    "partial_bound_method": """
import functools
from anyio import to_thread

class S:
    def _db_work(self):
        return self._db.list_attachment_items("b1")
    async def run(self):
        await to_thread.run_sync(functools.partial(self._db_work))
""",
    "transitive_chain": """
from anyio import to_thread

class S:
    def _deep(self):
        return self._db.get_attachment_batch("b1")
    def _mid(self):
        return self._deep()
    async def run(self):
        await to_thread.run_sync(self._mid)
""",
    "threadpool_bound_method": """
from example_framework.concurrency import run_in_threadpool

async def run(db):
    await run_in_threadpool(db.list_all_attachment_items)
""",
    "asyncio_to_thread_bound": """
import asyncio

async def run(self):
    await asyncio.to_thread(self._db.close)
""",
    "partial_module_db_attribute": """
import functools
from anyio import to_thread

async def run(db):
    await to_thread.run_sync(functools.partial(db.quick_check))
""",
    "sqlite3_connection": """
import sqlite3
from anyio import to_thread

async def run(conn):
    await to_thread.run_sync(lambda: conn.execute("select 1"))
""",
    # Renamed Database-port holders (Phases 1-2). ``_staging_db`` /
    # ``_intake_store`` are unambiguous global names; ``_attachment_store``
    # in an unverified class is conservatively direct (ambiguous fallback),
    # and in a port-annotated class it is direct by derivation.
    "renamed_attachment_store": """
import functools
from anyio import to_thread

class S:
    def _db_work(self):
        return self._attachment_store.list_all_attachment_batches()
    async def run(self):
        await to_thread.run_sync(functools.partial(self._db_work))
""",
    "direct_attachment_store_port": """
import functools
from anyio import to_thread

class ReaperLike:
    def __init__(self, db: AttachmentStore):
        self._attachment_store = db
    def _db_work(self):
        return self._attachment_store.list_all_attachment_batches()
    async def run(self):
        await to_thread.run_sync(functools.partial(self._db_work))
""",
    # Derivation proof (F06-02): the attribute name is in no global set,
    # no registry, and not the ambiguous fallback name — only the
    # AttachmentStore-annotated __init__ can classify it as direct.
    "derived_direct_port_custom_attr": """
from anyio import to_thread

class CustomStore:
    def __init__(self, db: AttachmentStore):
        self._backend_db = db
    async def run(self):
        def _worker():
            return self._backend_db.list_all_attachment_batches()
        await to_thread.run_sync(_worker)
""",
    "renamed_staging_db": """
from anyio import to_thread

class S:
    async def run(self):
        def _worker():
            self._staging_db.add_attachment_item("b1", "i1")
        await to_thread.run_sync(_worker)
""",
    "renamed_intake_store": """
from anyio import to_thread

class S:
    async def run(self):
        await to_thread.run_sync(
            lambda: self._intake_store.accept_attachment_item("b1")
        )
""",
}

SAFE_SNIPPETS = {
    "nested_worker_fs_only": """
import os
from anyio import to_thread

class S:
    async def run(self):
        def _worker():
            os.unlink("/tmp/x")
        await to_thread.run_sync(_worker)
""",
    "partial_method_fs_only": """
import functools
import os
from anyio import to_thread

class S:
    def _fs_work(self):
        return os.lstat("/tmp/x")
    async def run(self):
        await to_thread.run_sync(functools.partial(self._fs_work))
""",
    "asyncio_to_thread_os_unlink": """
import asyncio
import os

async def run(path):
    await asyncio.to_thread(os.unlink, path)
""",
    "lambda_fs_only": """
from anyio import to_thread

async def run(remove):
    await to_thread.run_sync(lambda: remove())
""",
    "similar_name_fs_only": """
import os
from anyio import to_thread

class S:
    async def run(self):
        def _worker():
            return os.lstat(self._staging_root)
        await to_thread.run_sync(_worker)
""",
    # F-06: OutboxWorker._attachment_store is a StagingStore file-I/O
    # wrapper (its read() surface never touches SQLite), NOT a Database
    # holder; accessing it in a worker must not be a false positive.
    "wrapper_staging_store_read": """
from anyio import to_thread

class OutboxWorker:
    def __init__(self, attachment_store=None):
        self._attachment_store = attachment_store
    async def run(self):
        def _worker():
            return self._attachment_store.read("tok123", 5)
        await to_thread.run_sync(_worker)
""",
    # Derivation proof (F06-02): _attachment_store in a class absent from
    # the verified registries would fall back to conservative-direct; only
    # the StagingStore annotation derivation can classify it as a wrapper.
    "derived_wrapper_custom_class": """
from anyio import to_thread

class CustomWorker:
    def __init__(self, store: StagingStore):
        self._attachment_store = store
    async def run(self):
        def _worker():
            return self._attachment_store.read("tok123", 5)
        await to_thread.run_sync(_worker)
""",
}


@pytest.mark.parametrize("name", sorted(UNSAFE_SNIPPETS))
def test_negative_control_is_rejected(name: str) -> None:
    """Unsafe examples (direct, partial, transitive, threadpool) must be caught."""
    sites = scan_source(UNSAFE_SNIPPETS[name], f"<negative:{name}>")
    assert sites, f"control {name} contains no offload site"
    assert any(s.touches_db for s in sites), (
        f"unsafe snippet {name} was NOT rejected: {sites}"
    )


@pytest.mark.parametrize("name", sorted(SAFE_SNIPPETS))
def test_positive_control_is_accepted(name: str) -> None:
    """Filesystem-only offloads must not be rejected."""
    sites = scan_source(SAFE_SNIPPETS[name], f"<positive:{name}>")
    assert sites, f"control {name} contains no offload site"
    assert not any(s.touches_db for s in sites), (
        f"safe snippet {name} wrongly rejected: {sites}"
    )


# The renamed Database-port holder attributes whose names are unambiguous
# direct holders in every class (SOLID R1 Phases 1-2, bot/attachments.py).
# If any name is dropped from DB_HOLDER_ATTRS, both this test and the
# matching UNSAFE_SNIPPETS negative controls above fail.
RENAMED_DIRECT_HOLDER_ATTRS = frozenset({"_staging_db", "_intake_store"})


def test_renamed_direct_holder_attrs_are_recognized() -> None:
    """Renamed direct Database holders must be detected as database access."""
    assert RENAMED_DIRECT_HOLDER_ATTRS <= DB_HOLDER_ATTRS
    for attr in sorted(RENAMED_DIRECT_HOLDER_ATTRS):
        source = f"""
from anyio import to_thread

class S:
    async def run(self):
        def _worker():
            return self.{attr}.get_attachment_batch("b1")
        await to_thread.run_sync(_worker)
"""
        sites = scan_source(source, f"<renamed:{attr}>")
        assert sites, f"no offload site found for {attr}"
        assert sites[0].touches_db is True, (
            f"renamed holder {attr} not detected as database access: {sites}"
        )


def test_attachment_store_classification_is_class_aware() -> None:
    """``_attachment_store`` follows ownership, not the name alone (F-06).

    Direct Database-port context and unverified classes are rejected;
    the verified ``StagingStore`` wrapper context (``OutboxWorker``) is
    legitimate file-I/O access and must not be a false positive.
    """
    direct = scan_source(
        UNSAFE_SNIPPETS["direct_attachment_store_port"], "<class-aware:direct>"
    )
    assert direct and direct[0].touches_db is True, direct

    wrapper = scan_source(
        SAFE_SNIPPETS["wrapper_staging_store_read"], "<class-aware:wrapper>"
    )
    assert wrapper and wrapper[0].touches_db is False, wrapper

    unknown = scan_source(
        UNSAFE_SNIPPETS["renamed_attachment_store"], "<class-aware:unknown>"
    )
    assert unknown and unknown[0].touches_db is True, unknown


def test_annotation_derived_holder_classification() -> None:
    """Classification must come from ``__init__`` annotations (F06-01/02).

    Both snippets use attribute/class names covered by no global set, no
    verified registry, and (for the direct case) not the ambiguous
    fallback — so they pass only while ``_derive_holders`` is genuinely
    connected to the ``_Index`` walk. Disconnecting derivation fails both.
    """
    direct = scan_source(
        UNSAFE_SNIPPETS["derived_direct_port_custom_attr"], "<derived:direct>"
    )
    assert direct and direct[0].touches_db is True, direct

    wrapper = scan_source(
        SAFE_SNIPPETS["derived_wrapper_custom_class"], "<derived:wrapper>"
    )
    assert wrapper and wrapper[0].touches_db is False, wrapper


def _class_init_facts(tree: ast.AST, cls_name: str) -> dict[str, tuple[str, set[str]]]:
    """``{attr: (param_name, annotation_type_names)}`` from ``__init__``."""
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ClassDef) and node.name == cls_name):
            continue
        facts: dict[str, tuple[str, set[str]]] = {}
        for item in node.body:
            if not (
                isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name == "__init__"
            ):
                continue
            ann_by_param = {
                arg.arg: _annotation_type_names(arg.annotation)
                for arg in (*item.args.args, *item.args.kwonlyargs)
            }
            for stmt in ast.walk(item):
                targets: list[ast.AST] = []
                value: ast.AST | None = None
                if isinstance(stmt, ast.Assign):
                    targets, value = list(stmt.targets), stmt.value
                elif isinstance(stmt, ast.AnnAssign):
                    targets, value = [stmt.target], stmt.value
                if not isinstance(value, ast.Name):
                    continue
                for target in targets:
                    if (
                        isinstance(target, ast.Attribute)
                        and isinstance(target.value, ast.Name)
                        and target.value.id == "self"
                    ):
                        facts[target.attr] = (
                            value.id,
                            ann_by_param.get(value.id, set()),
                        )
        return facts
    raise AssertionError(f"class {cls_name} not found in production source")


def _assigned_ctor_name(tree: ast.AST, var_name: str) -> str | None:
    """Constructor name ``var_name`` is assigned from, or ``None``."""
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and any(
                isinstance(t, ast.Name) and t.id == var_name for t in node.targets
            )
        ):
            return node.value.func.id
    return None


def _outbox_attachment_store_arg(tree: ast.AST) -> str | None:
    """Variable passed as ``attachment_store=`` to ``OutboxWorker(...)``."""
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "OutboxWorker"
        ):
            for kw in node.keywords:
                if kw.arg == "attachment_store" and isinstance(kw.value, ast.Name):
                    return kw.value.id
    return None


def test_holder_classification_matches_production_wiring() -> None:
    """The registries must describe the actual production ownership (F-06).

    If attachments/outbox/app wiring changes, this fails loudly instead of
    letting the scanner classification silently drift from reality.
    """
    att_tree = ast.parse(
        (REPO_ROOT / "bot" / "attachments.py").read_text(encoding="utf-8")
    )
    out_tree = ast.parse((REPO_ROOT / "bot" / "outbox.py").read_text(encoding="utf-8"))
    app_tree = ast.parse((REPO_ROOT / "bot" / "app.py").read_text(encoding="utf-8"))

    reaper = _class_init_facts(att_tree, "AttachmentReaper")
    assert reaper["_attachment_store"][1] & DIRECT_DB_PORT_TYPES
    staging = _class_init_facts(att_tree, "StagingStore")
    assert staging["_staging_db"][1] & DIRECT_DB_PORT_TYPES
    service = _class_init_facts(att_tree, "AttachmentService")
    assert service["_intake_store"][1] & DIRECT_DB_PORT_TYPES

    worker = _class_init_facts(out_tree, "OutboxWorker")
    param_name, param_ann = worker["_attachment_store"]
    assert param_name == "attachment_store"
    assert not (param_ann & DIRECT_DB_PORT_TYPES), param_ann

    var = _outbox_attachment_store_arg(app_tree)
    assert var is not None
    assert _assigned_ctor_name(app_tree, var) == "StagingStore"

    assert ("AttachmentReaper", "_attachment_store") in VERIFIED_DIRECT_HOLDERS
    assert ("StagingStore", "_staging_db") in VERIFIED_DIRECT_HOLDERS
    assert ("AttachmentService", "_intake_store") in VERIFIED_DIRECT_HOLDERS
    assert ("OutboxWorker", "_attachment_store") in VERIFIED_WRAPPER_HOLDERS

    att_idx, out_idx = _Index(att_tree), _Index(out_tree)
    assert _is_db_holder_attr(att_idx, "AttachmentReaper", "_attachment_store") is True
    assert _is_db_holder_attr(att_idx, "StagingStore", "_staging_db") is True
    assert _is_db_holder_attr(att_idx, "AttachmentService", "_intake_store") is True
    assert _is_db_holder_attr(out_idx, "OutboxWorker", "_attachment_store") is False
