from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class AccountOut(BaseModel):
    id: str
    account_number: str
    bank: str
    account_name: Optional[str] = None
    source: str


class TransactionOut(BaseModel):
    id: str
    date: str
    description: str
    amount: str
    type: str
    category: str
    category_source: Optional[str] = None
    bank: str
    account: str
    source: str
    tags: Optional[str] = None
    counts_as_spend: bool


class CategoryUpdate(BaseModel):
    category: str


class SummaryOut(BaseModel):
    month: str
    total_in: str
    total_out: str
    net: str
    spend: str
    transaction_count: int
    by_category: dict[str, str]
    by_account: dict[str, str]
    largest_category: Optional[str] = None


class BudgetLineOut(BaseModel):
    category: str
    budget: str
    spent: str
    remaining: str
    percent_used: float
    over_budget: bool


class MerchantOut(BaseModel):
    merchant: str
    amount: str
    count: int


class CategoryOut(BaseModel):
    name: str
    budget: Optional[int] = None


class ImportResultOut(BaseModel):
    file_name: str
    inserted: int
    skipped: int
    errors: list[str] = Field(default_factory=list)


class TrendPointOut(BaseModel):
    month: str
    spend: str


class NormalizeResultOut(BaseModel):
    updated: int


class DedupeResultOut(BaseModel):
    internal_transfers: int
    duplicate_groups: int
    transactions_tagged: int


class CategorizeRequest(BaseModel):
    use_llm: bool = False
    recategorize: bool = False
    model: Optional[str] = None
    batch_size: Optional[int] = Field(None, ge=1, le=100)


class CategorizeResultOut(BaseModel):
    rule_applied: int
    llm_applied: int
    llm_failed: int
    llm_low_confidence: int
    unchanged: int
