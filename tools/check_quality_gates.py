#!/usr/bin/env python3
"""Offline checker for the QW quality-workflow gates.

Enforces the invariants that `docs/quality/QUALITY-WORKFLOW.md` (QW-P0B) declares but
nothing verifies: the six stages exist, the four templates exist and are referenced,
`AGENTS.md` carries the independence rule, every Python tool named in `AGENTS.md` section 1
is declared in the requirements files, documentation links resolve, the status vocabulary
stays consistent with the contract, and `pytest.ini` matches the QW-P1 timeout and warning
policy (G7).

Read-only at runtime: no writes, no caches, no network, no subprocesses, standard library
only. Exits 0 only when every gate passes.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

CONTRACT_REL = "docs/quality/QUALITY-WORKFLOW.md"
AGENTS_REL = "AGENTS.md"
TEMPLATES_REL = "docs/quality/templates"
REQUIREMENTS_RELS = ("requirements-dev.txt", "requirements.txt")

STAGES: tuple[tuple[int, str], ...] = (
    (1, "Preflight and requirements contract"),
    (2, "Design and impact mapping"),
    (3, "Test-first implementation"),
    (4, "Risk-based verification"),
    (5, "Code quality and simplification"),
    (6, "Evidence-based delivery gate"),
)

TEMPLATES: tuple[str, ...] = (
    "01-task-intake.md",
    "02-implementation-plan.md",
    "03-verification-evidence.md",
    "04-independent-review.md",
)

# Module name (as typed after `python -m`) -> distribution name, where they differ.
MODULE_DISTS: dict[str, str] = {
    "pip_audit": "pip-audit",
    "pytest_cov": "pytest-cov",
    "pytest_asyncio": "pytest-asyncio",
    "pytest_timeout": "pytest-timeout",
    "pytest_xdist": "pytest-xdist",
}

# pytest flags that only work when a plugin distribution is installed.
PYTEST_PLUGIN_FLAGS: dict[str, str] = {
    "--cov": "pytest-cov",
    "--cov-report": "pytest-cov",
    "--cov-fail-under": "pytest-cov",
    "--timeout": "pytest-timeout",
    "--timeout-method": "pytest-timeout",
    "--benchmark": "pytest-benchmark",
    "--numprocesses": "pytest-xdist",
}

# Lifecycle words that would compete with the contract's vocabulary if used as statuses.
FOREIGN_STATUSES = frozenset(
    {"OPEN", "CLOSED", "RESOLVED", "WONTFIX", "IN_PROGRESS", "NEW", "ACCEPTED", "REJECTED", "DEFERRED"}
)

BACKTICK_TOKEN = re.compile(r"`([A-Z][A-Z0-9_]{1,})`")
MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
STAGE_HEADING = re.compile(r"^###\s+Stage\s+(\d+)\s*[—–-]\s*(.+?)\s*$", re.MULTILINE)
PY_M_MODULE = re.compile(r"\bpython[0-9.]*\s+-m\s+([A-Za-z_][A-Za-z0-9_.]*)")
PYTEST_FLAG = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]+)")


@dataclass
class Finding:
    gate: str
    path: str
    line: int | None
    message: str

    def render(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"  {where}: {self.message}"


@dataclass
class GateResult:
    gate: str
    title: str
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.findings


def normalise(text: str) -> str:
    """Lowercase, strip markdown emphasis/backticks, collapse whitespace."""
    stripped = re.sub(r"[*_`]", "", text)
    return re.sub(r"\s+", " ", stripped).strip().lower()


def normalise_dist(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).strip().lower()


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def read(root: Path, rel: str, findings: list[Finding], gate: str) -> str | None:
    path = root / rel
    if not path.is_file():
        findings.append(Finding(gate, rel, None, "required file is missing"))
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:  # pragma: no cover - unreadable file
        findings.append(Finding(gate, rel, None, f"cannot read file: {exc}"))
        return None


def declared_distributions(root: Path) -> tuple[set[str], list[Finding]]:
    """Collect distribution names from the requirements files, following -r includes."""
    declared: set[str] = set()
    findings: list[Finding] = []
    seen: set[str] = set()

    def parse(rel: str, depth: int) -> None:
        if rel in seen or depth > 3:
            return
        seen.add(rel)
        path = root / rel
        if not path.is_file():
            findings.append(Finding("G4", rel, None, "requirements file declared in G4 is missing"))
            return
        for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if line.startswith("-r "):
                parse(line[3:].strip(), depth + 1)
                continue
            if line.startswith("-"):
                continue
            match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)", line)
            if match:
                declared.add(normalise_dist(match.group(1)))

    for rel in REQUIREMENTS_RELS:
        parse(rel, 0)
    return declared, findings


def agents_section_one(text: str) -> list[tuple[int, str]]:
    """Return (line number, content) for the AGENTS.md section 1 block."""
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if re.match(r"^1\.\s+Project commands", line):
            start = index + 1
            break
    if start is None:
        return []
    body: list[tuple[int, str]] = []
    for index in range(start, len(lines)):
        if re.match(r"^\d+\.\s+\S", lines[index]):
            break
        body.append((index + 1, lines[index]))
    return body


def gate_g1(root: Path) -> GateResult:
    result = GateResult("G1", "six workflow stages are defined in the contract")
    text = read(root, CONTRACT_REL, result.findings, "G1")
    if text is None:
        return result

    headings: dict[int, list[tuple[int, str]]] = {}
    for match in STAGE_HEADING.finditer(text):
        number = int(match.group(1))
        headings.setdefault(number, []).append((line_of(text, match.start()), match.group(2)))

    for number, title in STAGES:
        found = headings.get(number, [])
        if not found:
            result.findings.append(
                Finding("G1", CONTRACT_REL, None, f"stage {number} heading ('Stage {number} — {title}') is missing")
            )
            continue
        if len(found) > 1:
            result.findings.append(
                Finding("G1", CONTRACT_REL, found[1][0], f"stage {number} is defined more than once")
            )
        line, heading_title = found[0]
        if not heading_title.startswith(title):
            result.findings.append(
                Finding("G1", CONTRACT_REL, line, f"stage {number} is titled '{heading_title}', expected '{title}…'")
            )
    result.notes.append(f"{len(headings)} stage headings parsed")
    return result


def gate_g2(root: Path) -> GateResult:
    result = GateResult("G2", "exactly four templates exist and are referenced by the contract")
    contract = read(root, CONTRACT_REL, result.findings, "G2")
    templates_dir = root / TEMPLATES_REL

    if not templates_dir.is_dir():
        result.findings.append(Finding("G2", TEMPLATES_REL, None, "templates directory is missing"))
    else:
        present = sorted(p.name for p in templates_dir.iterdir() if p.is_file() and p.suffix == ".md")
        for name in TEMPLATES:
            if name not in present:
                result.findings.append(Finding("G2", f"{TEMPLATES_REL}/{name}", None, "template is missing"))
        extra = [name for name in present if name not in TEMPLATES]
        if extra:
            result.findings.append(
                Finding("G2", TEMPLATES_REL, None, f"unexpected extra templates: {', '.join(extra)}")
            )
        if len(present) != len(TEMPLATES):
            result.findings.append(
                Finding("G2", TEMPLATES_REL, None, f"expected exactly {len(TEMPLATES)} templates, found {len(present)}")
            )

    for name in TEMPLATES:
        path = templates_dir / name
        if not path.is_file():
            continue
        if path.stat().st_size < 200:
            result.findings.append(Finding("G2", f"{TEMPLATES_REL}/{name}", None, "template looks empty or truncated"))

    if contract is not None:
        for name in TEMPLATES:
            reference = f"templates/{name}"
            if reference not in contract:
                result.findings.append(
                    Finding("G2", CONTRACT_REL, None, f"contract does not reference '{reference}'")
                )
    return result


def gate_g3(root: Path) -> GateResult:
    result = GateResult("G3", "AGENTS.md links the contract and states the independence rule")
    agents = read(root, AGENTS_REL, result.findings, "G3")
    contract = read(root, CONTRACT_REL, result.findings, "G3")
    if agents is None:
        return result

    flat_agents = normalise(agents)
    if CONTRACT_REL not in agents:
        result.findings.append(Finding("G3", AGENTS_REL, None, f"does not reference '{CONTRACT_REL}'"))

    rule = "self-review is not independent review"
    if rule not in flat_agents:
        result.findings.append(
            Finding("G3", AGENTS_REL, None, "missing the rule 'Self-review is NOT independent review'")
        )
    for phrase in ("separate identity", "read-only"):
        if phrase not in flat_agents:
            result.findings.append(
                Finding("G3", AGENTS_REL, None, f"independent-review requirement '{phrase}' is missing")
            )

    if contract is not None:
        flat_contract = normalise(contract)
        for phrase in (rule, "separate identity", "read-only scope"):
            if phrase not in flat_contract:
                result.findings.append(
                    Finding("G3", CONTRACT_REL, None, f"contract lost the authoritative rule '{phrase}'")
                )
    return result


def gate_g4(root: Path) -> GateResult:
    result = GateResult("G4", "Python tooling in AGENTS.md section 1 is declared in requirements")
    agents = read(root, AGENTS_REL, result.findings, "G4")
    if agents is None:
        return result
    section = agents_section_one(agents)
    if not section:
        result.findings.append(Finding("G4", AGENTS_REL, None, "section 1 'Project commands and environment' not found"))
        return result

    declared, dep_findings = declared_distributions(root)
    result.findings.extend(dep_findings)
    stdlib = getattr(sys, "stdlib_module_names", frozenset())

    os_tools: set[str] = set()
    modules_checked = 0
    for lineno, content in section:
        for match in PY_M_MODULE.finditer(content):
            module = match.group(1)
            modules_checked += 1
            top = module.split(".")[0]
            if top in stdlib:
                continue
            dist = normalise_dist(MODULE_DISTS.get(top, top))
            if dist not in declared:
                result.findings.append(
                    Finding(
                        "G4",
                        AGENTS_REL,
                        lineno,
                        f"`python -m {module}` needs distribution '{dist}', not declared in "
                        f"{' or '.join(REQUIREMENTS_RELS)}",
                    )
                )

        if re.search(r"-m\s+pytest\b", content):
            for flag in PYTEST_FLAG.findall(content):
                dist = PYTEST_PLUGIN_FLAGS.get(flag)
                if dist and dist not in declared:
                    result.findings.append(
                        Finding(
                            "G4",
                            AGENTS_REL,
                            lineno,
                            f"pytest flag '{flag}' needs plugin distribution '{dist}', not declared in "
                            f"{' or '.join(REQUIREMENTS_RELS)}",
                        )
                    )

        for tool in ("node", "npm", "gh", "sh", "pip", "bash"):
            if re.search(rf"(?<![\w-]){tool}(?![\w-])", content):
                os_tools.add(tool)

    result.notes.append(f"{modules_checked} `python -m` invocations checked against {len(declared)} declared distributions")
    if os_tools:
        result.notes.append(
            "OS tools referenced (not Python dependencies, not gated): " + ", ".join(sorted(os_tools))
        )
    return result


def quality_docs(root: Path) -> list[Path]:
    docs = [root / CONTRACT_REL]
    templates_dir = root / TEMPLATES_REL
    if templates_dir.is_dir():
        docs.extend(sorted(templates_dir.glob("*.md")))
    docs.append(root / AGENTS_REL)
    return [p for p in docs if p.is_file()]


def gate_g5(root: Path) -> GateResult:
    result = GateResult("G5", "documentation links resolve to existing files")
    checked = 0
    for path in quality_docs(root):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(root).as_posix()
        for match in MD_LINK.finditer(text):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0]
            if not clean:
                continue
            checked += 1
            resolved = (path.parent / clean).resolve()
            if not resolved.exists():
                result.findings.append(
                    Finding("G5", rel, line_of(text, match.start()), f"link target '{clean}' does not exist")
                )
    result.notes.append(f"{checked} relative links resolved")
    return result


def gate_g6(root: Path) -> GateResult:
    result = GateResult("G6", "status vocabulary is consistent with the contract")

    def section(text: str, number: int) -> tuple[str, int]:
        pattern = re.compile(rf"^##\s+{number}\.\s+.*$", re.MULTILINE)
        match = pattern.search(text)
        if not match:
            return "", 0
        rest = text[match.end():]
        nxt = re.search(r"^##\s+\d+\.\s+", rest, re.MULTILINE)
        body = rest[: nxt.start()] if nxt else rest
        return body, line_of(text, match.end())

    contract = read(root, CONTRACT_REL, result.findings, "G6")
    if contract is None:
        return result

    body, _ = section(contract, 8)
    if not body:
        result.findings.append(Finding("G6", CONTRACT_REL, None, "section 8 'Status vocabulary' not found"))
        return result

    defined = set(BACKTICK_TOKEN.findall(body))
    required = {"DONE", "PARTIAL", "BLOCKED", "UNVERIFIED"}
    missing = sorted(required - defined)
    if missing:
        result.findings.append(
            Finding("G6", CONTRACT_REL, None, f"status vocabulary lacks: {', '.join(missing)}")
        )
    if not any(token.endswith("REVIEW_BLOCKED") or token.startswith("NOT_REVIEWED") for token in defined):
        result.findings.append(
            Finding("G6", CONTRACT_REL, None, "status vocabulary lacks a review-gate status token")
        )

    for token in ("E6", "E7", "E8"):
        if not re.search(rf"\|\s*`{token}`\s*\|", contract):
            result.findings.append(
                Finding("G6", CONTRACT_REL, None, f"evidence class {token} is not defined; review/acceptance/publication cannot be distinguished")
            )

    allowed = defined | {"PASS", "PASS_WITH_NOTES", "FAIL", "N/A"}

    targets = [(CONTRACT_REL, contract)] + [
        (f"{TEMPLATES_REL}/{name}", (root / TEMPLATES_REL / name).read_text(encoding="utf-8"))
        for name in TEMPLATES
        if (root / TEMPLATES_REL / name).is_file()
    ]
    status_like = re.compile(r"^status$", re.IGNORECASE)
    for rel, text in targets:
        for lineno, line in enumerate(text.splitlines(), 1):
            tokens = BACKTICK_TOKEN.findall(line)
            if not tokens:
                continue
            cells = [cell.strip(" *|`") for cell in line.strip().strip("|").split("|")]
            label = cells[0] if cells else ""
            if status_like.match(label) or re.match(r"^\**status\**\s*:", line.strip(), re.IGNORECASE):
                for token in tokens:
                    if token not in allowed:
                        result.findings.append(
                            Finding("G6", rel, lineno, f"status '{token}' is not defined in the contract")
                        )
            for token in tokens:
                if token in FOREIGN_STATUSES:
                    result.findings.append(
                        Finding("G6", rel, lineno, f"status '{token}' competes with the contract vocabulary")
                    )
    result.notes.append(f"contract defines {len(defined)} status tokens")
    return result


PYTEST_INI_REL = "pytest.ini"

# QW-P1 policy — docs/quality/QUALITY-WORKFLOW.md §11.2 and
# docs/reviews/OHB2-QW-P1-PYTEST-TIMEOUT-AND-WARNING-POLICY-20261130.md.
QW_P1_TIMEOUT = "60"
QW_P1_TIMEOUT_METHOD = "thread"
QW_P1_ALLOWED_IGNORES: tuple[tuple[str, str], ...] = (
    # OHB2-REMOVE-MINI-APP: استثناء `starlette.testclient` اتشال — starlette مابقيتش
    # تبعية، والإشارة لفئتها كانت بتفشّل قراءة `pytest.ini` لو الحزمة مش مثبّتة.
    ("The anyio.abc.BlockingPortal alias is deprecated", "DeprecationWarning"),
    ("Deprecated since version v22.2", "DeprecationWarning"),
)
# Categories that would swallow a whole family of warnings instead of naming one.
QW_P1_BROAD_CATEGORIES = frozenset({"", "warning", "exception", "baseexception"})

INI_KEY = re.compile(r"^([A-Za-z_][\w-]*)\s*=\s*(.*)$")


def parse_ini_values(text: str) -> dict[str, list[tuple[int, str]]]:
    """`key -> [(lineno, value)]`, honouring pytest's indented continuation lines."""
    values: dict[str, list[tuple[int, str]]] = {}
    key: str | None = None
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped[0] in "#;" or stripped.startswith("["):
            continue
        if line[0].isspace() and key is not None:
            values[key].append((lineno, stripped))
            continue
        match = INI_KEY.match(stripped)
        if not match:
            key = None
            continue
        key = match.group(1).strip().lower()
        values.setdefault(key, [])
        if match.group(2).strip():
            values[key].append((lineno, match.group(2).strip()))
    return values


def gate_g7(root: Path) -> GateResult:
    result = GateResult("G7", "pytest.ini matches the QW-P1 timeout and warning policy")
    text = read(root, PYTEST_INI_REL, result.findings, "G7")
    if text is None:
        return result
    values = parse_ini_values(text)

    def expect_single(key: str, expected: str) -> None:
        entries = values.get(key)
        if not entries:
            result.findings.append(
                Finding("G7", PYTEST_INI_REL, None, f"'{key}' is not declared; QW-P1 requires '{expected}'")
            )
            return
        for lineno, value in entries:
            if value != expected:
                result.findings.append(
                    Finding("G7", PYTEST_INI_REL, lineno, f"'{key}' is '{value}'; QW-P1 requires '{expected}'")
                )

    expect_single("timeout", QW_P1_TIMEOUT)
    expect_single("timeout_method", QW_P1_TIMEOUT_METHOD)

    entries = values.get("filterwarnings")
    if not entries:
        result.findings.append(
            Finding(
                "G7",
                PYTEST_INI_REL,
                None,
                "'filterwarnings' is not declared; QW-P1 requires 'error' as the default action",
            )
        )
        return result

    allowed = dict(QW_P1_ALLOWED_IGNORES)
    seen: set[str] = set()
    for position, (lineno, raw) in enumerate(entries):
        parts = [part.strip() for part in raw.split(":")]
        action = parts[0].lower()
        if position == 0:
            if action != "error" or any(part for part in parts[1:]):
                result.findings.append(
                    Finding("G7", PYTEST_INI_REL, lineno, f"the default action must be a bare 'error'; found '{raw}'")
                )
            continue
        if action != "ignore":
            result.findings.append(
                Finding(
                    "G7",
                    PYTEST_INI_REL,
                    lineno,
                    f"only scoped 'ignore:' exceptions may follow 'error'; found '{raw}'",
                )
            )
            continue
        if len(parts) < 3:
            result.findings.append(
                Finding("G7", PYTEST_INI_REL, lineno, f"'ignore:' must scope both message and category; found '{raw}'")
            )
            continue
        message, category = parts[1], parts[2]
        if not message:
            result.findings.append(
                Finding(
                    "G7",
                    PYTEST_INI_REL,
                    lineno,
                    f"exception '{raw}' is too broad; it must name the exact message",
                )
            )
            continue
        if any(part for part in parts[3:]):
            result.findings.append(
                Finding("G7", PYTEST_INI_REL, lineno, "module/line scoping is not part of the documented QW-P1 exceptions")
            )
            continue
        if category.lower() in QW_P1_BROAD_CATEGORIES:
            result.findings.append(
                Finding("G7", PYTEST_INI_REL, lineno, f"category '{category}' is too broad; name one third-party warning")
            )
            continue
        if message not in allowed:
            result.findings.append(
                Finding("G7", PYTEST_INI_REL, lineno, f"undocumented warning exception for '{message}'")
            )
            continue
        if category != allowed[message]:
            result.findings.append(
                Finding(
                    "G7",
                    PYTEST_INI_REL,
                    lineno,
                    f"'{message}' must be scoped to '{allowed[message]}', found '{category}'",
                )
            )
            continue
        if message in seen:
            result.findings.append(
                Finding("G7", PYTEST_INI_REL, lineno, f"duplicate exception for '{message}'")
            )
            continue
        seen.add(message)

    for message, _ in QW_P1_ALLOWED_IGNORES:
        if message not in seen:
            result.findings.append(
                Finding("G7", PYTEST_INI_REL, None, f"documented QW-P1 exception is missing: '{message}'")
            )
    result.notes.append(f"{len(entries)} filterwarnings entries checked")
    return result


GATES = (gate_g1, gate_g2, gate_g3, gate_g4, gate_g5, gate_g6, gate_g7)


def find_root(start: Path) -> Path | None:
    for candidate in [start, *start.parents]:
        if (candidate / AGENTS_REL).is_file() and (candidate / CONTRACT_REL).is_file():
            return candidate
    return None


def run(root: Path) -> list[GateResult]:
    results: list[GateResult] = []
    for gate in GATES:
        try:
            results.append(gate(root))
        except Exception as exc:  # a crash must fail the gate, never pass silently
            name = gate.__name__.replace("gate_", "").upper()
            broken = GateResult(name, "gate crashed")
            broken.findings.append(Finding(name, "-", None, f"internal error: {exc.__class__.__name__}: {exc}"))
            results.append(broken)
    return results


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the QW quality-workflow gates (offline, read-only).")
    parser.add_argument("--root", help="repository root (default: discovered from this file)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable output")
    parser.add_argument("--quiet", action="store_true", help="only print failing gates")
    args = parser.parse_args(list(argv) if argv is not None else None)

    root = Path(args.root).resolve() if args.root else find_root(Path(__file__).resolve().parent)
    if root is None or not (root / AGENTS_REL).is_file():
        message = f"cannot locate repository root from {args.root or __file__}"
        if args.json:
            print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
        else:
            print(f"error: {message}", file=sys.stderr)
        return 2

    results = run(root)
    ok = all(r.ok for r in results)

    if args.json:
        print(
            json.dumps(
                {
                    "ok": ok,
                    "root": str(root),
                    "gates": [
                        {
                            "gate": r.gate,
                            "title": r.title,
                            "ok": r.ok,
                            "notes": r.notes,
                            "findings": [
                                {"path": f.path, "line": f.line, "message": f.message} for f in r.findings
                            ],
                        }
                        for r in results
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for result in results:
            if args.quiet and result.ok:
                continue
            status = "PASS" if result.ok else "FAIL"
            print(f"{result.gate} {status}  {result.title}")
            for finding in result.findings:
                print(finding.render())
            for note in result.notes:
                print(f"  note: {note}")
        print()
        print("quality gates: " + ("OK" if ok else "VIOLATIONS FOUND"))

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
