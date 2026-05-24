from decimal import Decimal
from pathlib import Path

import pytest

from parsers.hdfc_credit_card_pdf import (
    normalize_card_number,
    parse_all_hdfc_credit_card_pdf,
)
from parsers.peek import peek_statement_file
from parsers.registry import detect_parser
from services.import_service import import_statement_file
from services.statement_selection import select_statements_to_import

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CC_SAMPLE_A = FIXTURES / "hdfc_cc_sample_a.pdf"
CC_SAMPLE_B = FIXTURES / "hdfc_cc_sample_b.pdf"

# Optional: real statements/ PDFs for local integration runs (gitignored)
CC_LOCAL = Path(__file__).resolve().parents[1] / "statements" / "credit_card_upi.PDF"


def test_normalize_card_number_anonymizes_masked_pan():
    first = normalize_card_number("000123456XXXXXX1111")
    second = normalize_card_number("000123456XXXXXX1111")
    other = normalize_card_number("000987654XXXXXX2222")
    assert first == second
    assert first.startswith("hdfc-cc-")
    assert first != other


@pytest.mark.skipif(not CC_LOCAL.exists(), reason="local HDFC CC sample not present")
def test_detect_parser():
    parser = detect_parser(CC_LOCAL)
    assert parser is not None
    assert parser.name == "hdfc_credit_card_pdf"


@pytest.mark.skipif(not CC_LOCAL.exists(), reason="local HDFC CC sample not present")
def test_parse_multiple_cards():
    statements = parse_all_hdfc_credit_card_pdf(CC_LOCAL)
    assert len(statements) >= 2
    accounts = {stmt.account.account_number for stmt in statements}
    assert len(accounts) == len(statements)
    assert all(acc.startswith("hdfc-cc-") for acc in accounts)
    assert sum(len(s.transactions) for s in statements) > 0


@pytest.mark.skipif(not CC_LOCAL.exists(), reason="local HDFC CC sample not present")
def test_find_transaction_by_merchant():
    statements = parse_all_hdfc_credit_card_pdf(CC_LOCAL)
    all_tx = [tx for stmt in statements for tx in stmt.transactions]
    zepto = next(
        (tx for tx in all_tx if "ZEPTO" in tx.description.upper() and tx.type == "debit"),
        None,
    )
    if zepto is not None:
        assert zepto.source == "credit_card"
        assert zepto.amount < 0


@pytest.mark.skipif(
    not CC_SAMPLE_A.exists() or not CC_SAMPLE_B.exists(),
    reason="duplicate CC PDF fixtures not present",
)
def test_duplicate_pdf_files_deduped():
    candidates = [peek_statement_file(CC_SAMPLE_A), peek_statement_file(CC_SAMPLE_B)]
    candidates = [c for c in candidates if c is not None]
    assert candidates[0].statement_key == candidates[1].statement_key
    selection = select_statements_to_import(candidates)
    assert len(selection.to_import) == 1
    assert len(selection.skipped_duplicate) == 1


@pytest.mark.skipif(not CC_LOCAL.exists(), reason="local HDFC CC sample not present")
def test_import_idempotent(tmp_path):
    db_path = tmp_path / "test.db"
    first = import_statement_file(CC_LOCAL, db_path=db_path)
    second = import_statement_file(CC_LOCAL, db_path=db_path)
    assert first.inserted > 0
    assert second.inserted == 0
    assert second.skipped == first.inserted
