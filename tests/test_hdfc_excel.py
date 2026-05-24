from decimal import Decimal
from pathlib import Path

import pytest

from parsers.hdfc_excel import parse_hdfc_excel
from parsers.registry import detect_parser, parse_statement
from services.import_service import import_statement_file

HDFC_LOCAL = (
    Path(__file__).resolve().parents[1] / "statements" / "Acct Statement_0612_17052026_20.55.02.xls"
)


@pytest.mark.skipif(not HDFC_LOCAL.exists(), reason="local HDFC Excel sample not present")
def test_detect_parser():
    parser = detect_parser(HDFC_LOCAL)
    assert parser is not None
    assert parser.name == "hdfc_excel"


@pytest.mark.skipif(not HDFC_LOCAL.exists(), reason="local HDFC Excel sample not present")
def test_parse_hdfc_metadata_and_count():
    result = parse_hdfc_excel(HDFC_LOCAL)
    assert result.account.bank == "HDFC"
    assert result.account.account_number.isdigit()
    assert len(result.account.account_number) >= 8
    assert result.account.period_start is not None
    assert len(result.transactions) >= 1


@pytest.mark.skipif(not HDFC_LOCAL.exists(), reason="local HDFC Excel sample not present")
def test_salary_credit():
    result = parse_hdfc_excel(HDFC_LOCAL)
    salary = next(
        (tx for tx in result.transactions if "salary" in tx.description.lower()),
        None,
    )
    if salary is not None:
        assert salary.type == "credit"
        assert salary.amount > 0


@pytest.mark.skipif(not HDFC_LOCAL.exists(), reason="local HDFC Excel sample not present")
def test_registry_parse_statement():
    parser, result = parse_statement(HDFC_LOCAL)
    assert parser.name == "hdfc_excel"
    assert len(result.transactions) >= 1


@pytest.mark.skipif(not HDFC_LOCAL.exists(), reason="local HDFC Excel sample not present")
def test_import_is_idempotent(tmp_path):
    db_path = tmp_path / "test.db"
    first = import_statement_file(HDFC_LOCAL, db_path=db_path)
    second = import_statement_file(HDFC_LOCAL, db_path=db_path)
    assert first.inserted >= 1
    assert second.inserted == 0
    assert second.skipped == first.inserted
