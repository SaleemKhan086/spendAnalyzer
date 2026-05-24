from __future__ import annotations

from datetime import date
from typing import Optional
from decimal import Decimal

from db.schema import Account, TransactionRecord
from services.analytics import (
    budget_status,
    detect_anomalies,
    export_transactions,
    include_in_spend,
    monthly_summary,
    parse_month,
    top_merchants,
)


def _tx(
    tx_id: str,
    *,
    amount: str,
    category: str = "Food",
    description: str = "Swiggy",
    tags: Optional[str] = None,
    account_id: str = "pnb-1",
) -> TransactionRecord:
    value = Decimal(amount)
    return TransactionRecord(
        id=tx_id,
        account_id=account_id,
        date=date(2026, 4, 10),
        description=description,
        amount=value,
        type="credit" if value > 0 else "debit",
        source="bank",
        category=category,
        tags=tags,
    )


def test_include_in_spend_skips_transfer_and_duplicate_tag():
    assert include_in_spend(_tx("1", amount="-100")) is True
    assert include_in_spend(_tx("2", amount="-100", category="Transfer")) is False
    assert include_in_spend(_tx("3", amount="-100", tags="exclude:spend")) is False
    assert include_in_spend(_tx("4", amount="500", category="Income")) is False


def test_monthly_summary_totals():
    period = parse_month("2026-04")
    records = [
        _tx("1", amount="50000", category="Income", description="Salary"),
        _tx("2", amount="-250", category="Food"),
        _tx("3", amount="-100", category="Transport", description="Uber"),
        _tx("4", amount="-50", category="Transfer", description="ATM"),
    ]
    accounts = {
        "pnb-1": Account(
            id="pnb-1",
            account_number="123",
            bank="PNB",
            source="bank",
        )
    }
    summary = monthly_summary(records, accounts, period)
    assert summary.total_in == Decimal("50000")
    assert summary.total_out == Decimal("400")
    assert summary.spend == Decimal("350")
    assert summary.by_category["Food"] == Decimal("250")
    assert summary.by_category["Transport"] == Decimal("100")


def test_top_merchants():
    period = parse_month("2026-04")
    records = [
        _tx("1", amount="-100", description="Swiggy"),
        _tx("2", amount="-200", description="Swiggy"),
        _tx("3", amount="-50", description="Uber"),
    ]
    merchants = top_merchants(records, period, limit=5)
    assert merchants[0].merchant == "Swiggy"
    assert merchants[0].amount == Decimal("300")
    assert merchants[0].count == 2


def test_budget_status():
    period = parse_month("2026-04")
    records = [_tx("1", amount="-12000", category="Food")]
    lines = budget_status(records, period)
    food = next(line for line in lines if line.category == "Food")
    assert food.budget == Decimal("15000")
    assert food.spent == Decimal("12000")
    assert food.remaining == Decimal("3000")


def test_detect_anomalies_flags_large_tx():
    period = parse_month("2026-04")
    records = [
        _tx("1", amount="-100", category="Food"),
        _tx("2", amount="-120", category="Food"),
        _tx("3", amount="-500", category="Food", description="Big meal"),
    ]
    anomalies = detect_anomalies(records, period, multiplier=Decimal("2"))
    assert any(item.transaction_id == "3" for item in anomalies)


def test_export_json(tmp_path):
    records = [_tx("1", amount="-100")]
    accounts = {"pnb-1": Account(id="pnb-1", account_number="123", bank="PNB", source="bank")}
    output = tmp_path / "out.json"
    count = export_transactions(
        records,
        accounts,
        start=date(2026, 4, 1),
        end=date(2026, 4, 30),
        fmt="json",
        output=output,
    )
    assert count == 1
    assert "Swiggy" in output.read_text(encoding="utf-8")
