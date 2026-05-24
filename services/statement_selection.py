from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from models.statement_candidate import StatementCandidate


@dataclass
class SelectionResult:
    to_import: list[StatementCandidate] = field(default_factory=list)
    skipped_duplicate: list[tuple[Path, Path, str]] = field(default_factory=list)
    skipped_no_parser: list[tuple[Path, str]] = field(default_factory=list)


def select_statements_to_import(candidates: list[StatementCandidate]) -> SelectionResult:
    """Pick one file per statement; prefer structured formats (CSV/Excel) over PDF."""
    result = SelectionResult()
    if not candidates:
        return result

    groups: dict[str, list[StatementCandidate]] = {}
    for candidate in candidates:
        groups.setdefault(candidate.statement_key, []).append(candidate)

    _merge_groups_by_filename_stem(groups)

    for group in groups.values():
        _resolve_group(group, result)

    return result


def _merge_groups_by_filename_stem(groups: dict[str, list[StatementCandidate]]) -> None:
    """Merge groups that share a filename stem when period metadata is incomplete."""
    stem_to_keys: dict[str, list[str]] = {}
    for key, members in list(groups.items()):
        if len(members) != 1:
            continue
        candidate = members[0]
        if candidate.period_start is not None and candidate.period_end is not None:
            continue
        stem = candidate.filename_stem
        stem_to_keys.setdefault(stem, []).append(key)

    for keys in stem_to_keys.values():
        if len(keys) < 2:
            continue
        primary = keys[0]
        for other in keys[1:]:
            groups[primary].extend(groups.pop(other))


def _resolve_group(group: list[StatementCandidate], result: SelectionResult) -> None:
    importable = [c for c in group if c.has_parser]
    if not importable:
        for candidate in group:
            result.skipped_no_parser.append(
                (candidate.path, f"No parser for {candidate.bank} {candidate.path.suffix}")
            )
        return

    ranked = sorted(
        importable,
        key=lambda c: (c.format_priority, c.path.name),
        reverse=True,
    )
    winner = ranked[0]
    result.to_import.append(winner)

    for candidate in group:
        if candidate.path == winner.path:
            continue
        if candidate.has_parser:
            result.skipped_duplicate.append(
                (
                    candidate.path,
                    winner.path,
                    f"Same statement as {winner.path.name} (preferred format)",
                )
            )
        else:
            result.skipped_duplicate.append(
                (
                    candidate.path,
                    winner.path,
                    f"Duplicate of {winner.path.name} (no structured parser)",
                )
            )
