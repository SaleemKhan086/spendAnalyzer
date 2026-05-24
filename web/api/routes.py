from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from db.repository import TransactionRepository
from db.schema import TransactionRecord
from services.analytics import (
    available_month_labels,
    budget_status,
    format_amount,
    include_in_spend,
    load_category_budgets,
    monthly_spend_series,
    monthly_summary,
    parse_month,
    top_merchants,
)
from services.categorize_service import run_categorization
from services.categorizer_rules import load_category_names
from services.dedupe_service import apply_dedupe_tags, find_cross_source_duplicates, tag_internal_transfers
from services.import_service import import_statement_file
from web.api.deps import STATEMENTS_DIR, get_repository
from web.api.schemas import (
    AccountOut,
    BudgetLineOut,
    CategorizeRequest,
    CategorizeResultOut,
    CategoryOut,
    CategoryUpdate,
    DedupeResultOut,
    ImportResultOut,
    MerchantOut,
    NormalizeResultOut,
    SummaryOut,
    TransactionOut,
    TrendPointOut,
)

router = APIRouter()


def _filter_records(
    records: list[TransactionRecord],
    accounts: dict,
    account_numbers: Optional[list[str]],
) -> list[TransactionRecord]:
    if not account_numbers:
        return records
    allowed = set(account_numbers)
    filtered: list[TransactionRecord] = []
    for record in records:
        acc = accounts.get(record.account_id)
        number = acc.account_number if acc else record.account_id
        if number in allowed:
            filtered.append(record)
    return filtered


def _fix_record_out(record: TransactionRecord, accounts: dict) -> TransactionOut:
    acc = accounts.get(record.account_id)
    bank = acc.bank if acc else ""
    account_number = acc.account_number if acc else record.account_id
    return TransactionOut(
        id=record.id,
        date=record.date.isoformat(),
        description=record.description or "",
        amount=str(record.amount),
        type=record.type,
        category=record.category or "Uncategorized",
        category_source=record.category_source,
        bank=bank,
        account=account_number,
        source=record.source,
        tags=record.tags,
        counts_as_spend=include_in_spend(record),
    )


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(repo: TransactionRepository = Depends(get_repository)) -> list[AccountOut]:
    return [
        AccountOut(
            id=account.id,
            account_number=account.account_number,
            bank=account.bank,
            account_name=account.account_name,
            source=account.source,
        )
        for account in repo.list_accounts()
    ]


@router.get("/months", response_model=list[str])
def list_months(repo: TransactionRepository = Depends(get_repository)) -> list[str]:
    return available_month_labels(repo.fetch_all_transactions())


@router.get("/categories", response_model=list[CategoryOut])
def list_categories() -> list[CategoryOut]:
    budgets = load_category_budgets()
    return [CategoryOut(name=name, budget=budgets.get(name)) for name in load_category_names()]


@router.get("/transactions", response_model=list[TransactionOut])
def list_transactions(
    month: str = Query(..., description="YYYY-MM"),
    account: Optional[list[str]] = Query(None, description="Account numbers"),
    category: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    spend_only: bool = Query(False),
    repo: TransactionRepository = Depends(get_repository),
) -> list[TransactionOut]:
    period = parse_month(month)
    accounts = {item.id: item for item in repo.list_accounts()}
    records = _filter_records(
        repo.fetch_transactions_between(period.start, period.end),
        accounts,
        account,
    )
    results: list[TransactionOut] = []

    for record in records:
        if category and (record.category or "Uncategorized") != category:
            continue
        if search and search.lower() not in (record.description or "").lower():
            continue
        if spend_only and not include_in_spend(record):
            continue
        results.append(_fix_record_out(record, accounts))

    return results


@router.patch("/transactions/{transaction_id}", response_model=TransactionOut)
def update_transaction_category(
    transaction_id: str,
    body: CategoryUpdate,
    repo: TransactionRepository = Depends(get_repository),
) -> TransactionOut:
    record = repo.session.get(TransactionRecord, transaction_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if body.category not in load_category_names():
        raise HTTPException(status_code=400, detail="Unknown category")
    repo.set_category(transaction_id, body.category, "manual")
    repo.commit()
    repo.session.refresh(record)
    accounts = {item.id: item for item in repo.list_accounts()}
    return _fix_record_out(record, accounts)


@router.get("/summary", response_model=SummaryOut)
def get_summary(
    month: str = Query(...),
    account: Optional[list[str]] = Query(None),
    repo: TransactionRepository = Depends(get_repository),
) -> SummaryOut:
    period = parse_month(month)
    accounts = repo.accounts_by_id()
    records = _filter_records(
        repo.fetch_transactions_between(period.start, period.end),
        accounts,
        account,
    )
    summary = monthly_summary(records, accounts, period)
    largest = None
    if summary.by_category:
        cat, amount = max(summary.by_category.items(), key=lambda item: item[1])
        largest = f"{cat} ({format_amount(amount)})"
    return SummaryOut(
        month=summary.month,
        total_in=format_amount(summary.total_in),
        total_out=format_amount(summary.total_out),
        net=format_amount(summary.net),
        spend=format_amount(summary.spend),
        transaction_count=summary.transaction_count,
        by_category={key: format_amount(value) for key, value in summary.by_category.items()},
        by_account={key: format_amount(value) for key, value in summary.by_account.items()},
        largest_category=largest,
    )


@router.get("/summary/trend", response_model=list[TrendPointOut])
def get_spend_trend(repo: TransactionRepository = Depends(get_repository)) -> list[TrendPointOut]:
    series = monthly_spend_series(repo.fetch_all_transactions())
    return [TrendPointOut(month=month, spend=format_amount(amount)) for month, amount in series]


@router.get("/budget-status", response_model=list[BudgetLineOut])
def get_budget_status(
    month: str = Query(...),
    account: Optional[list[str]] = Query(None),
    repo: TransactionRepository = Depends(get_repository),
) -> list[BudgetLineOut]:
    period = parse_month(month)
    accounts = repo.accounts_by_id()
    records = _filter_records(
        repo.fetch_transactions_between(period.start, period.end),
        accounts,
        account,
    )
    lines = budget_status(records, period)
    return [
        BudgetLineOut(
            category=line.category,
            budget=format_amount(line.budget),
            spent=format_amount(line.spent),
            remaining=format_amount(line.remaining),
            percent_used=line.percent_used,
            over_budget=line.remaining < 0,
        )
        for line in lines
    ]


@router.get("/merchants", response_model=list[MerchantOut])
def get_merchants(
    month: str = Query(...),
    top: int = Query(10, ge=1, le=50),
    account: Optional[list[str]] = Query(None),
    repo: TransactionRepository = Depends(get_repository),
) -> list[MerchantOut]:
    period = parse_month(month)
    accounts = repo.accounts_by_id()
    records = _filter_records(
        repo.fetch_transactions_between(period.start, period.end),
        accounts,
        account,
    )
    merchants = top_merchants(records, period, limit=top)
    return [
        MerchantOut(merchant=item.merchant, amount=format_amount(item.amount), count=item.count)
        for item in merchants
    ]


@router.post("/pipeline/normalize", response_model=NormalizeResultOut)
def pipeline_normalize(repo: TransactionRepository = Depends(get_repository)) -> NormalizeResultOut:
    updated = repo.normalize_all_descriptions()
    repo.commit()
    return NormalizeResultOut(updated=updated)


@router.post("/pipeline/dedupe", response_model=DedupeResultOut)
def pipeline_dedupe(repo: TransactionRepository = Depends(get_repository)) -> DedupeResultOut:
    records = repo.fetch_all_transactions()
    internal_transfers = tag_internal_transfers(records)
    groups = find_cross_source_duplicates(records)
    dedupe_result = apply_dedupe_tags(records, groups)
    repo.commit()
    return DedupeResultOut(
        internal_transfers=internal_transfers,
        duplicate_groups=len(dedupe_result.groups),
        transactions_tagged=dedupe_result.tagged,
    )


@router.post("/pipeline/categorize", response_model=CategorizeResultOut)
def pipeline_categorize(
    body: CategorizeRequest,
    repo: TransactionRepository = Depends(get_repository),
) -> CategorizeResultOut:
    result = run_categorization(
        repo,
        recategorize=body.recategorize,
        use_llm=body.use_llm,
        llm_model=body.model,
        llm_batch_size=body.batch_size,
    )
    return CategorizeResultOut(
        rule_applied=result.rule_applied,
        llm_applied=result.llm_applied,
        llm_failed=result.llm_failed,
        llm_low_confidence=result.llm_low_confidence,
        unchanged=result.unchanged,
    )


@router.post("/import", response_model=ImportResultOut)
async def import_statement(file: UploadFile = File(...)) -> ImportResultOut:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    STATEMENTS_DIR.mkdir(parents=True, exist_ok=True)
    dest = STATEMENTS_DIR / file.filename
    dest.write_bytes(await file.read())
    result = import_statement_file(dest)
    return ImportResultOut(
        file_name=result.file_name,
        inserted=result.inserted,
        skipped=result.skipped,
        errors=result.errors,
    )
