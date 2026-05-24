from decimal import Decimal

from utils.amounts import parse_indian_amount


def test_parse_with_commas():
    assert parse_indian_amount("7,000.00") == Decimal("7000.00")


def test_parse_balance_with_cr_suffix():
    assert parse_indian_amount("16,851.19 Cr.") == Decimal("16851.19")


def test_parse_empty():
    assert parse_indian_amount("") is None
    assert parse_indian_amount(None) is None
