import json

from datetime import date
from decimal import Decimal

from db.schema import TransactionRecord
from services.categorizer_llm import categorize_batch_with_llm


def _record(tx_id: str, description: str) -> TransactionRecord:
    return TransactionRecord(
        id=tx_id,
        account_id="acc-1",
        date=date(2026, 4, 1),
        description=description,
        amount=Decimal("-120.00"),
        type="debit",
        source="bank",
    )


def test_llm_batch_parsing_with_mock():
    records = [_record("abc123", "Unknown Cafe")]
    payload = {
        "items": [
            {"id": "abc123", "category": "Food", "confidence": 0.92},
        ]
    }

    def fake_chat(_prompt: str, _model: str) -> str:
        return json.dumps(payload)

    results, stats = categorize_batch_with_llm(records, chat_fn=fake_chat)
    assert stats.categorized == 1
    assert results[0].category == "Food"
    assert results[0].confidence >= 0.5
