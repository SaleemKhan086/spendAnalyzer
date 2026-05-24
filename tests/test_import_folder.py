from pathlib import Path

import pytest

from parsers.peek import peek_statement_file
from services.import_service import import_statements_folder
from services.statement_selection import select_statements_to_import

STATEMENTS_DIR = Path(__file__).resolve().parents[1] / "statements"


def _find_pnb_csv_pdf_pair(candidates):
    by_key: dict[str, list] = {}
    for candidate in candidates:
        if candidate.bank != "PNB":
            continue
        by_key.setdefault(candidate.statement_key, []).append(candidate)
    for group in by_key.values():
        csv_files = [c for c in group if c.path.suffix.lower() == ".csv"]
        pdf_files = [c for c in group if c.path.suffix.lower() == ".pdf"]
        if csv_files and pdf_files:
            return csv_files[0], pdf_files[0]
    return None, None


@pytest.mark.skipif(not STATEMENTS_DIR.exists(), reason="statements folder not present")
def test_peek_finds_all_statement_types():
    paths = list(STATEMENTS_DIR.iterdir())
    candidates = [peek_statement_file(p) for p in paths if p.is_file() and not p.name.startswith(".")]
    candidates = [c for c in candidates if c is not None]
    banks = {c.bank for c in candidates}
    assert "PNB" in banks
    assert "HDFC" in banks
    assert "Google Pay" in banks
    assert "HDFC Credit Card" in banks
    assert len(candidates) >= 4


@pytest.mark.skipif(not STATEMENTS_DIR.exists(), reason="statements folder not present")
def test_selection_skips_pnb_pdf_when_csv_present():
    candidates = [
        peek_statement_file(p)
        for p in STATEMENTS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in {".csv", ".pdf", ".xls", ".xlsx"}
    ]
    candidates = [c for c in candidates if c is not None]
    csv_file, pdf_file = _find_pnb_csv_pdf_pair(candidates)
    if csv_file is None or pdf_file is None:
        pytest.skip("No PNB csv/pdf pair in statements/")

    selection = select_statements_to_import(candidates)
    imported_paths = {c.path.resolve() for c in selection.to_import}
    skipped_paths = {item[0].resolve() for item in selection.skipped_duplicate}

    assert csv_file.path.resolve() in imported_paths
    assert pdf_file.path.resolve() in skipped_paths


@pytest.mark.skipif(not STATEMENTS_DIR.exists(), reason="statements folder not present")
def test_folder_import(tmp_path):
    db_path = tmp_path / "test.db"
    result = import_statements_folder(STATEMENTS_DIR, db_path=db_path)

    assert len(result.imported) >= 1
    assert result.total_inserted >= 1
    cc_imported = [item for item in result.imported if "credit_card" in item.file_name.lower()]
    cc_skipped = [
        item for item in result.skipped_duplicate if "credit_card" in item[0].name.lower()
    ]
    if cc_imported or cc_skipped:
        assert len(cc_imported) + len(cc_skipped) >= 1
