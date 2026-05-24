from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from db.repository import ImportResult, TransactionRepository
from models.statement_candidate import StatementCandidate
from parsers.peek import peek_statement_file
from parsers.registry import detect_parser, parse_all_statements
from services.statement_selection import SelectionResult, select_statements_to_import

_STATEMENT_EXTENSIONS = {".csv", ".xls", ".xlsx", ".pdf"}


@dataclass
class FolderImportResult:
    imported: list[ImportResult] = field(default_factory=list)
    skipped_duplicate: list[tuple[Path, Path, str]] = field(default_factory=list)
    skipped_no_parser: list[tuple[Path, str]] = field(default_factory=list)
    errors: list[tuple[Path, str]] = field(default_factory=list)

    @property
    def total_inserted(self) -> int:
        return sum(item.inserted for item in self.imported)


def import_statement_file(
    path: Path,
    *,
    db_path: Path | None = None,
    update_existing: bool = False,
) -> ImportResult:
    path = path.resolve()
    if not path.is_file():
        raise FileNotFoundError(path)

    parser = detect_parser(path)
    if parser is None:
        raise ValueError(
            f"No parser found for {path.name}. "
            "Supported: Google Pay PDF, HDFC Credit Card PDF, PNB CSV, HDFC Excel (.xls/.xlsx)."
        )

    statements = parse_all_statements(path)
    repo = TransactionRepository.from_path(db_path)
    try:
        inserted = 0
        skipped = 0
        errors: list[str] = []
        import_id = 0
        for statement in statements:
            result = repo.import_statement(
                statement,
                parser_name=parser.name,
                update_existing=update_existing,
            )
            inserted += result.inserted
            skipped += result.skipped
            errors.extend(result.errors)
            import_id = result.import_id
        return ImportResult(
            file_name=path.name,
            inserted=inserted,
            skipped=skipped,
            errors=errors,
            import_id=import_id,
        )
    finally:
        repo.session.close()


def import_statements_folder(
    folder: Path,
    *,
    db_path: Path | None = None,
    update_existing: bool = False,
) -> FolderImportResult:
    folder = folder.resolve()
    if not folder.is_dir():
        raise NotADirectoryError(folder)

    candidates = _discover_candidates(folder)
    selection = select_statements_to_import(candidates)
    outcome = FolderImportResult(
        skipped_duplicate=selection.skipped_duplicate,
        skipped_no_parser=selection.skipped_no_parser,
    )

    for candidate in selection.to_import:
        try:
            result = import_statement_file(
                candidate.path,
                db_path=db_path,
                update_existing=update_existing,
            )
            outcome.imported.append(result)
        except Exception as exc:  # noqa: BLE001 — continue with other files
            outcome.errors.append((candidate.path, str(exc)))

    return outcome


def _discover_candidates(folder: Path) -> list[StatementCandidate]:
    candidates: list[StatementCandidate] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        if path.name.startswith("."):
            continue
        if path.suffix.lower() not in _STATEMENT_EXTENSIONS:
            continue
        candidate = peek_statement_file(path)
        if candidate is not None:
            candidates.append(candidate)
    return candidates


def import_pnb_csv_file(
    path: Path,
    *,
    db_path: Path | None = None,
    update_existing: bool = False,
) -> ImportResult:
    """Backward-compatible alias."""
    return import_statement_file(path, db_path=db_path, update_existing=update_existing)
