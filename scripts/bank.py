"""Parse topics.md into Topic and Angle records."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

LEVELS = ("junior", "mid", "senior")
_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


class BankError(ValueError):
    """topics.md is malformed."""


@dataclass(frozen=True)
class Topic:
    id: str
    name: str
    levels: frozenset[str]
    runnable: bool


@dataclass(frozen=True)
class Angle:
    id: str
    name: str
    levels: frozenset[str]
    mc: bool
    code: bool
    judgment: bool
    needs_runnable: bool


_TOPIC_COLS = ["id", "topic", "levels", "runnable"]
_ANGLE_COLS = ["id", "angle", "levels", "mc", "code", "judgment", "needs_runnable"]


def _parse_levels(cell: str, where: str) -> frozenset[str]:
    value = cell.strip().lower()
    if value == "all":
        return frozenset(LEVELS)
    levels = [p.strip() for p in value.split(",")]
    for level in levels:
        if level not in LEVELS:
            raise BankError(f"{where}: unknown level {level!r}")
    return frozenset(levels)


def _parse_bool(cell: str, where: str) -> bool:
    value = cell.strip().lower()
    if value not in ("yes", "no"):
        raise BankError(f"{where}: expected yes/no, got {cell.strip()!r}")
    return value == "yes"


def _table_rows(text: str, heading: str, columns: list[str]) -> list[list[str]]:
    """Return data rows of the first table under `## heading`."""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip().lower() == f"## {heading}".lower():
            start = i + 1
            break
    if start is None:
        raise BankError(f"missing '## {heading}' section")

    table: list[str] = []
    for line in lines[start:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        if stripped.startswith("|"):
            table.append(stripped)
        elif table:
            break  # table ended
    if len(table) < 2:
        raise BankError(f"'{heading}' section has no table")

    def cells(row: str) -> list[str]:
        return [c.strip() for c in row.strip("|").split("|")]

    header = [c.lower() for c in cells(table[0])]
    if header != columns:
        raise BankError(f"'{heading}' table header must be {columns}, got {header}")
    rows = []
    for row in table[2:]:  # skip header and separator
        parts = cells(row)
        if len(parts) != len(columns):
            raise BankError(f"'{heading}' row has {len(parts)} cells, expected {len(columns)}: {row}")
        rows.append(parts)
    return rows


def _check_id(item_id: str, seen: set[str], kind: str) -> None:
    if not _ID_RE.match(item_id):
        raise BankError(f"{kind} id {item_id!r} must be lowercase kebab-case")
    if item_id in seen:
        raise BankError(f"duplicate {kind} id {item_id!r}")
    seen.add(item_id)


def parse_bank(text: str) -> tuple[list[Topic], list[Angle]]:
    topics: list[Topic] = []
    seen: set[str] = set()
    for tid, name, levels, runnable in _table_rows(text, "Topics", _TOPIC_COLS):
        _check_id(tid, seen, "topic")
        topics.append(Topic(tid, name, _parse_levels(levels, tid), _parse_bool(runnable, tid)))

    angles: list[Angle] = []
    seen = set()
    for aid, name, levels, mc, code, judgment, needs in _table_rows(text, "Angles", _ANGLE_COLS):
        _check_id(aid, seen, "angle")
        angles.append(
            Angle(
                aid,
                name,
                _parse_levels(levels, aid),
                _parse_bool(mc, aid),
                _parse_bool(code, aid),
                _parse_bool(judgment, aid),
                _parse_bool(needs, aid),
            )
        )
    return topics, angles


def load_bank(path: Path | None = None) -> tuple[list[Topic], list[Angle]]:
    if path is None:
        path = Path(__file__).resolve().parent.parent / "topics.md"
    return parse_bank(Path(path).read_text(encoding="utf-8"))
