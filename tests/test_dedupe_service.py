from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from db.schema import TransactionRecord
from services.dedupe_service import (
    apply_dedupe_tags,
    find_cross_source_duplicates,
    tag_internal_transfers,
)


def _tx(
    tx_id: str,
    *,
    source: str,
    description: str,
    amount: str = "-500.00",
    cheque_number: Optional[str] = None,
    raw: Optional[str] = None,
) -> TransactionRecord:
    return TransactionRecord(
        id=tx_id,
        account_id="acc-1",
        date=date(2026, 4, 1),
        description=description,
        amount=Decimal(amount),
        type="debit",
        source=source,
        cheque_number=cheque_number,
        raw=raw,
    )


def test_find_cross_source_by_upi_id():
    bank = _tx(
        "bank-1",
        source="bank",
        description="UPI/DR/112233445566/Zerodha",
        raw="UPI/DR/112233445566/Zerodha",
    )
    gpay = _tx(
        "gpay-1",
        source="gpay",
        description="Zerodha",
        cheque_number="112233445566",
    )
    groups = find_cross_source_duplicates([bank, gpay])
    assert len(groups) == 1
    assert groups[0].primary_id == "bank-1"
    assert "gpay-1" in groups[0].member_ids


def test_find_cross_source_same_merchant():
    bank = _tx("bank-2", source="bank", description="Swiggy")
    gpay = _tx("gpay-2", source="gpay", description="Swiggy")
    groups = find_cross_source_duplicates([bank, gpay])
    assert len(groups) == 1


def test_apply_dedupe_tags_marks_duplicate():
    bank = _tx("bank-3", source="bank", description="Zepto")
    gpay = _tx("gpay-3", source="gpay", description="Zepto")
    groups = find_cross_source_duplicates([bank, gpay])
    result = apply_dedupe_tags([bank, gpay], groups)
    assert result.tagged == 1
    assert "duplicate_of:bank-3" in (gpay.tags or "")
    assert "exclude:spend" in (gpay.tags or "")


def test_tag_internal_transfers():
    record = _tx("bank-4", source="bank", description="Credit Card Bill Payment")
    updated = tag_internal_transfers([record])
    assert updated == 1
    assert record.category == "Transfer"
    assert "exclude:spend" in (record.tags or "")
