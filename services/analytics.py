from __future__ import annotations

import calendar
import csv
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

import yaml

from db.schema import Account, TransactionRecord

_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "categories.yaml"
_EXCLUDE_SPEND_TAG = "exclude:spend"
_SKIP_SPEND_CATEGORIES = frozenset({"Transfer", "Income"})


@dataclass(frozen=True)
class DateRange:
    label: str
    start: date
    end: date


MonthRange = DateRange  # alias


@dataclass
class MonthlySummary:
    month: str
    total_in: Decimal = Decimal("0")
    total_out: Decimal = Decimal("0")
    net: Decimal = Decimal("0")
    spend: Decimal = Decimal("0")
    by_category: dict[str, Decimal] = field(default_factory=dict)
    by_account: dict[str, Decimal] = field(default_factory=dict)
    transaction_count: int = 0


@dataclass(frozen=True)
class MerchantTotal:
    merchant: str
    amount: Decimal
    count: int


@dataclass(frozen=True)
class BudgetLine:
    category: str
    budget: Decimal
    spent: Decimal
    remaining: Decimal
    percent_used: float


@dataclass(frozen=True)
class RecurringPattern:
    merchant: str
    typical_amount: Decimal
    count: int
    months: list[str]


@dataclass(frozen=True)
class Anomaly:
    transaction_id: str
    date: date
    description: str
    amount: Decimal
    category: str
    reason: str


def resolve_date_range(
    *,
    month: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
) -> DateRange:
    if month:
        return parse_month(month)
    if from_date:
        if not to_date:
            raise ValueError("--to is required when using --from")
        start = parse_date(from_date)
        end = parse_date(to_date)
        return DateRange(label=f"{from_date}..{to_date}", start=start, end=end)
    raise ValueError("--month or --from/--to is required")


def parse_month(value: str) -> DateRange:
    parts = value.strip().split("-")
    if len(parts) != 2:
        raise ValueError(f"Month must be YYYY-MM, got {value!r}")
    year, month = int(parts[0]), int(parts[1])
    if month < 1 or month > 12:
        raise ValueError(f"Invalid month in {value!r}")
    last_day = calendar.monthrange(year, month)[1]
    start = date(year, month, 1)
    end = date(year, month, last_day)
    return DateRange(label=f"{year:04d}-{month:02d}", start=start, end=end)


def parse_date(value: str) -> date:
    parts = value.strip().split("-")
    if len(parts) != 3:
        raise ValueError(f"Date must be YYYY-MM-DD, got {value!r}")
    return date(int(parts[0]), int(parts[1]), int(parts[2]))


def include_in_spend(record: TransactionRecord) -> bool:
    if record.amount >= 0:
        return False
    if record.category in _SKIP_SPEND_CATEGORIES:
        return False
    if record.tags and _EXCLUDE_SPEND_TAG in record.tags:
        return False
    return True


def monthly_summary(
    records: list[TransactionRecord],
    accounts: dict[str, Account],
    period: DateRange,
) -> MonthlySummary:
    summary = MonthlySummary(month=period.label)
    in_range = [record for record in records if period.start <= record.date <= period.end]
    summary.transaction_count = len(in_range)

    for record in in_range:
        account_label = _account_label(accounts.get(record.account_id), record.account_id)
        if record.amount > 0:
            summary.total_in += record.amount
        elif record.amount < 0:
            summary.total_out += abs(record.amount)
            if include_in_spend(record):
                spend_amount = abs(record.amount)
                summary.spend += spend_amount
                category = record.category or "Uncategorized"
                summary.by_category[category] = summary.by_category.get(category, Decimal("0")) + spend_amount
                summary.by_account[account_label] = (
                    summary.by_account.get(account_label, Decimal("0")) + spend_amount
                )

    summary.net = summary.total_in - summary.total_out
    return summary


def top_merchants(
    records: list[TransactionRecord],
    period: DateRange,
    *,
    limit: int = 10,
) -> list[MerchantTotal]:
    totals: dict[str, tuple[Decimal, int]] = defaultdict(lambda: (Decimal("0"), 0))
    for record in records:
        if not (period.start <= record.date <= period.end):
            continue
        if not include_in_spend(record):
            continue
        merchant = (record.description or "Unknown").strip() or "Unknown"
        amount, count = totals[merchant]
        totals[merchant] = (amount + abs(record.amount), count + 1)

    ranked = [
        MerchantTotal(merchant=name, amount=amount, count=count)
        for name, (amount, count) in totals.items()
    ]
    ranked.sort(key=lambda item: (item.amount, item.count), reverse=True)
    return ranked[:limit]


def budget_status(
    records: list[TransactionRecord],
    period: DateRange,
) -> list[BudgetLine]:
    budgets = load_category_budgets()
    spent_by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))

    for record in records:
        if not (period.start <= record.date <= period.end):
            continue
        if not include_in_spend(record):
            continue
        category = record.category or "Uncategorized"
        spent_by_category[category] += abs(record.amount)

    lines: list[BudgetLine] = []
    for category, budget_raw in budgets.items():
        if budget_raw is None:
            continue
        budget = Decimal(str(budget_raw))
        spent = spent_by_category.get(category, Decimal("0"))
        remaining = budget - spent
        percent = float(spent / budget * 100) if budget else 0.0
        lines.append(
            BudgetLine(
                category=category,
                budget=budget,
                spent=spent,
                remaining=remaining,
                percent_used=percent,
            )
        )

    for category, spent in sorted(spent_by_category.items()):
        if category in budgets:
            continue
        lines.append(
            BudgetLine(
                category=category,
                budget=Decimal("0"),
                spent=spent,
                remaining=-spent,
                percent_used=0.0,
            )
        )

    lines.sort(key=lambda line: line.spent, reverse=True)
    return lines


def detect_recurring(
    records: list[TransactionRecord],
    *,
    min_count: int = 3,
) -> list[RecurringPattern]:
    groups: dict[str, list[TransactionRecord]] = defaultdict(list)
    for record in records:
        if not include_in_spend(record):
            continue
        merchant = (record.description or "").strip().lower()
        if len(merchant) < 3:
            continue
        groups[merchant].append(record)

    patterns: list[RecurringPattern] = []
    for merchant, items in groups.items():
        if len(items) < min_count:
            continue
        amounts = [abs(item.amount) for item in items]
        median = sorted(amounts)[len(amounts) // 2]
        if median <= 0:
            continue
        similar = [
            item
            for item in items
            if abs(abs(item.amount) - median) / median <= Decimal("0.10")
        ]
        if len(similar) < min_count:
            continue
        months = sorted({f"{item.date.year:04d}-{item.date.month:02d}" for item in similar})
        if len(months) < 2:
            continue
        patterns.append(
            RecurringPattern(
                merchant=similar[0].description or merchant,
                typical_amount=median,
                count=len(similar),
                months=months,
            )
        )

    patterns.sort(key=lambda item: (item.count, item.typical_amount), reverse=True)
    return patterns


def detect_anomalies(
    records: list[TransactionRecord],
    period: DateRange,
    *,
    multiplier: Decimal = Decimal("2.5"),
) -> list[Anomaly]:
    in_month = [
        record
        for record in records
        if period.start <= record.date <= period.end and include_in_spend(record)
    ]
    by_category: dict[str, list[Decimal]] = defaultdict(list)
    for record in in_month:
        category = record.category or "Uncategorized"
        by_category[category].append(abs(record.amount))

    averages = {
        category: sum(amounts) / len(amounts)
        for category, amounts in by_category.items()
        if amounts
    }

    anomalies: list[Anomaly] = []
    for record in in_month:
        category = record.category or "Uncategorized"
        average = averages.get(category)
        if average is None:
            continue
        amount = abs(record.amount)
        threshold = average * multiplier
        if amount <= threshold:
            continue
        anomalies.append(
            Anomaly(
                transaction_id=record.id,
                date=record.date,
                description=record.description,
                amount=amount,
                category=category,
                reason=f"{amount:.2f} is above {multiplier}x category avg ({average:.2f})",
            )
        )

    anomalies.sort(key=lambda item: item.amount, reverse=True)
    return anomalies


def export_transactions(
    records: list[TransactionRecord],
    accounts: dict[str, Account],
    *,
    start: date,
    end: date,
    fmt: str,
    output: Path,
) -> int:
    rows = [record for record in records if start <= record.date <= end]
    rows.sort(key=lambda record: (record.date, record.id))

    if fmt == "json":
        payload = [_record_to_dict(record, accounts) for record in rows]
        output.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    elif fmt == "csv":
        fieldnames = [
            "id",
            "date",
            "description",
            "amount",
            "type",
            "category",
            "category_source",
            "account",
            "bank",
            "source",
            "tags",
        ]
        with output.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for record in rows:
                writer.writerow(_record_to_dict(record, accounts))
    else:
        raise ValueError(f"Unsupported export format: {fmt}")

    return len(rows)


def load_category_budgets() -> dict[str, Optional[int]]:
    if not _CONFIG_PATH.exists():
        return {}
    with _CONFIG_PATH.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    budgets: dict[str, Optional[int]] = {}
    for item in data.get("categories", []):
        name = item.get("name")
        if name:
            budgets[name] = item.get("budget")
    return budgets


def _account_label(account: Account | None, account_id: str) -> str:
    if account is None:
        return account_id
    return f"{account.bank} ({account.account_number})"


def _record_to_dict(record: TransactionRecord, accounts: dict[str, Account]) -> dict[str, Any]:
    account = accounts.get(record.account_id)
    return {
        "id": record.id,
        "date": record.date.isoformat(),
        "description": record.description,
        "amount": str(record.amount),
        "type": record.type,
        "category": record.category,
        "category_source": record.category_source,
        "account": account.account_number if account else record.account_id,
        "bank": account.bank if account else "",
        "source": record.source,
        "tags": record.tags,
    }


def format_amount(value: Decimal) -> str:
    return f"{value:,.2f}"


def monthly_spend_series(records: list[TransactionRecord]) -> list[tuple[str, Decimal]]:
    """Return sorted (YYYY-MM, spend) pairs for trend charts."""
    by_month: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for record in records:
        if not include_in_spend(record):
            continue
        key = f"{record.date.year:04d}-{record.date.month:02d}"
        by_month[key] += abs(record.amount)
    return sorted(by_month.items())


def available_month_labels(records: list[TransactionRecord]) -> list[str]:
    months = {f"{record.date.year:04d}-{record.date.month:02d}" for record in records}
    return sorted(months, reverse=True)
