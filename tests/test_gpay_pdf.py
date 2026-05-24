import json
from decimal import Decimal
from pathlib import Path

import pytest

from parsers.gpay_pdf import (
    _parse_account_metadata,
    _parse_transactions,
    parse_gpay_pdf,
)
from parsers.registry import detect_parser
from services.import_service import import_statement_file

FIXTURES = Path(__file__).resolve().parent / "fixtures"

SAMPLE_GPAY_TEXT = """
Transactionstatementperiod Sent Received 01Feb2026-30Apr2026
9800000001, user@example.com
01Apr,2026 PaidtoZepto ₹524.00 10:30AM UPITransactionID:112233445566 PaidbyUPI
02Apr,2026 ReceivedfromAcmeCorp ₹1000.00 11:00AM UPITransactionID:998877665544 PaidbyBank
"""

GPAY_STATEMENT = FIXTURES / "gpay_statement_sample.pdf"


def test_parse_transactions_from_sample_text():
    transactions = _parse_transactions(SAMPLE_GPAY_TEXT, "9800000001")
    assert len(transactions) == 2

    debit = next(tx for tx in transactions if tx.type == "debit")
    assert debit.amount == Decimal("-524")
    assert "Zepto" in debit.description
    assert debit.cheque_number == "112233445566"
    tags = json.loads(debit.tags or "{}")
    assert tags["upi_id"] == "112233445566"

    credit = next(tx for tx in transactions if tx.type == "credit")
    assert credit.amount == Decimal("1000")
    assert "Acme" in credit.description
    assert credit.cheque_number == "998877665544"


def test_parse_account_metadata_from_sample_text(tmp_path):
    pdf_path = tmp_path / "gpay_statement_20260201_20260430.pdf"
    pdf_path.write_text("placeholder", encoding="utf-8")
    account = _parse_account_metadata(SAMPLE_GPAY_TEXT, pdf_path)
    assert account.account_number == "9800000001"
    assert account.bank == "Google Pay"
    assert account.period_start is not None


@pytest.mark.skipif(not GPAY_STATEMENT.exists(), reason="GPay PDF fixture not present")
def test_detect_parser_on_fixture():
    parser = detect_parser(GPAY_STATEMENT)
    assert parser is not None
    assert parser.name == "gpay_pdf"


@pytest.mark.skipif(not GPAY_STATEMENT.exists(), reason="GPay PDF fixture not present")
def test_parse_fixture_pdf():
    result = parse_gpay_pdf(GPAY_STATEMENT)
    assert result.account.bank == "Google Pay"
    assert len(result.transactions) >= 1


@pytest.mark.skipif(not GPAY_STATEMENT.exists(), reason="GPay PDF fixture not present")
def test_import_fixture_is_idempotent(tmp_path):
    db_path = tmp_path / "test.db"
    first = import_statement_file(GPAY_STATEMENT, db_path=db_path)
    second = import_statement_file(GPAY_STATEMENT, db_path=db_path)
    assert first.inserted >= 1
    assert second.inserted == 0
    assert second.skipped == first.inserted
