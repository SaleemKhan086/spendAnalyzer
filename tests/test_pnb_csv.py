from decimal import Decimal
from pathlib import Path

import pytest

from parsers.pnb_csv import parse_pnb_csv
from services.import_service import import_pnb_csv_file

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "pnb_minimal.csv"


def test_parse_pnb_fixture_metadata():
    result = parse_pnb_csv(FIXTURE)
    assert result.account.account_number == "1234567890123"
    assert result.account.ifsc == "PUNB0001234"
    assert result.account.period_start is not None
    assert len(result.transactions) == 2


def test_parse_fixture_withdrawal_is_negative_debit():
    result = parse_pnb_csv(FIXTURE)
    zerodha = next(
        tx for tx in result.transactions if "zerodha.example" in tx.description.lower()
    )
    assert zerodha.type == "debit"
    assert zerodha.amount == Decimal("-5100.00")


def test_import_fixture_is_idempotent(tmp_path):
    db_path = tmp_path / "test.db"
    first = import_pnb_csv_file(FIXTURE, db_path=db_path)
    second = import_pnb_csv_file(FIXTURE, db_path=db_path)
    assert first.inserted == 2
    assert second.inserted == 0
    assert second.skipped == 2
