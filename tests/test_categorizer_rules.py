from datetime import date
from decimal import Decimal

import pytest

from db.repository import TransactionRepository
from db.schema import Account, TransactionRecord
from services.categorizer_rules import categorize_by_rules, load_category_names
from services.categorize_service import run_categorization


def _record(
    description: str,
    *,
    amount: str = "-100.00",
    tx_type: str = "debit",
    source: str = "bank",
) -> TransactionRecord:
    return TransactionRecord(
        id="test-id-1",
        account_id="pnb-123",
        date=date(2026, 4, 1),
        description=description,
        amount=Decimal(amount),
        type=tx_type,
        source=source,
    )


def test_load_categories():
    names = load_category_names()
    assert "Food" in names
    assert "Uncategorized" in names


def test_rule_food_swiggy():
    category = categorize_by_rules(_record("Swiggy"))
    assert category == "Food"


def test_rule_income_salary_credit():
    category = categorize_by_rules(
        _record("MONTHLY SALARY ACME CORP", amount="50000.00", tx_type="credit")
    )
    assert category == "Income"


def test_rule_transfer_cc_bill():
    category = categorize_by_rules(_record("Credit Card Bill Payment"))
    assert category == "Transfer"


def test_rule_investments_zerodha():
    category = categorize_by_rules(_record("Zerodha"))
    assert category == "Investments"


def test_rule_no_match():
    category = categorize_by_rules(_record("Random Merchant XYZ"))
    assert category is None


@pytest.fixture
def repo_with_transactions(tmp_path):
    db_path = tmp_path / "cat.db"
    repo = TransactionRepository.from_path(db_path)
    account = Account(
        id="pnb-123",
        account_number="123",
        bank="PNB",
        source="bank",
    )
    repo.session.add(account)
    rows = [
        ("tx-food", "Swiggy", "-250.00", "debit"),
        ("tx-unknown", "Obscure Shop", "-99.00", "debit"),
    ]
    for tx_id, description, amount, tx_type in rows:
        repo.session.add(
            TransactionRecord(
                id=tx_id,
                account_id=account.id,
                date=date(2026, 4, 10),
                description=description,
                amount=Decimal(amount),
                type=tx_type,
                source="bank",
            )
        )
    repo.session.commit()
    yield repo
    repo.session.close()


def test_categorize_service_rules_only(repo_with_transactions):
    result = run_categorization(repo_with_transactions, use_llm=False)
    assert result.rule_applied == 1

    food = repo_with_transactions.session.get(TransactionRecord, "tx-food")
    unknown = repo_with_transactions.session.get(TransactionRecord, "tx-unknown")
    assert food.category == "Food"
    assert food.category_source == "rule"
    assert unknown.category is None
