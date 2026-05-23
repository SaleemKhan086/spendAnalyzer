from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_number: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    account_name: Mapped[Optional[str]] = mapped_column(String(255))
    bank: Mapped[str] = mapped_column(String(32), default="PNB")
    ifsc: Mapped[Optional[str]] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16), default="bank")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    transactions: Mapped[list["TransactionRecord"]] = relationship(back_populates="account")


class TransactionRecord(Base):
    __tablename__ = "transactions"
    __table_args__ = (UniqueConstraint("id", name="uq_transactions_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    type: Mapped[str] = mapped_column(String(8))
    source: Mapped[str] = mapped_column(String(16))
    category: Mapped[Optional[str]] = mapped_column(String(64))
    category_source: Mapped[Optional[str]] = mapped_column(String(16))
    tags: Mapped[Optional[str]] = mapped_column(Text)
    raw: Mapped[Optional[str]] = mapped_column(Text)
    balance: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2))
    cheque_number: Mapped[Optional[str]] = mapped_column(String(32))
    import_id: Mapped[Optional[int]] = mapped_column(ForeignKey("imports.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    account: Mapped["Account"] = relationship(back_populates="transactions")
    import_batch: Mapped[Optional["ImportBatch"]] = relationship(back_populates="transactions")


class ImportBatch(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    file_name: Mapped[str] = mapped_column(String(512))
    parser: Mapped[str] = mapped_column(String(64))
    account_id: Mapped[Optional[str]] = mapped_column(ForeignKey("accounts.id"))
    row_count: Mapped[int] = mapped_column(default=0)
    inserted_count: Mapped[int] = mapped_column(default=0)
    skipped_count: Mapped[int] = mapped_column(default=0)
    error_count: Mapped[int] = mapped_column(default=0)
    errors: Mapped[Optional[str]] = mapped_column(Text)
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    transactions: Mapped[list["TransactionRecord"]] = relationship(back_populates="import_batch")
