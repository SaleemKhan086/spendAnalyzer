from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.schema import Account, ImportBatch, TransactionRecord
from db.session import init_db
from models.transaction import ParsedStatement, Transaction


@dataclass
class ImportResult:
    file_name: str
    inserted: int
    skipped: int
    errors: list[str]
    import_id: int


class TransactionRepository:
    def __init__(self, session: Session):
        self.session = session

    @classmethod
    def from_path(cls, db_path: Path | None = None) -> "TransactionRepository":
        init_db(db_path)
        from db.session import get_session

        return cls(get_session(db_path))

    def _account_id(self, bank: str, account_number: str) -> str:
        slug = bank.strip().lower().replace(" ", "_")
        return f"{slug}-{account_number}"

    def upsert_account(self, statement: ParsedStatement) -> Account:
        info = statement.account
        account_id = self._account_id(info.bank, info.account_number)
        account = self.session.get(Account, account_id)
        if account is None:
            account = Account(
                id=account_id,
                account_number=info.account_number,
                account_name=info.account_name,
                bank=info.bank,
                ifsc=info.ifsc,
                source=info.source,
            )
            self.session.add(account)
        else:
            account.account_name = info.account_name or account.account_name
            account.ifsc = info.ifsc or account.ifsc
        return account

    def import_statement(
        self,
        statement: ParsedStatement,
        parser_name: str,
        *,
        update_existing: bool = False,
    ) -> ImportResult:
        account = self.upsert_account(statement)
        batch = ImportBatch(
            file_name=statement.source_file,
            parser=parser_name,
            account_id=account.id,
            row_count=len(statement.transactions),
        )
        self.session.add(batch)
        self.session.flush()

        inserted = 0
        skipped = 0
        errors: list[str] = []

        for tx in statement.transactions:
            try:
                if self._persist_transaction(tx, account.id, batch.id, update_existing):
                    inserted += 1
                else:
                    skipped += 1
            except Exception as exc:  # noqa: BLE001 — collect per-row failures
                errors.append(f"{tx.date} {tx.description[:40]}: {exc}")

        batch.inserted_count = inserted
        batch.skipped_count = skipped
        batch.error_count = len(errors)
        if errors:
            batch.errors = "\n".join(errors[:50])

        self.session.commit()
        return ImportResult(
            file_name=statement.source_file,
            inserted=inserted,
            skipped=skipped,
            errors=errors,
            import_id=batch.id,
        )

    def _persist_transaction(
        self,
        tx: Transaction,
        account_id: str,
        import_id: int,
        update_existing: bool,
    ) -> bool:
        existing = self.session.get(TransactionRecord, tx.id)
        if existing is not None:
            if update_existing:
                self._apply_tx(existing, tx, account_id, import_id)
            return False

        record = TransactionRecord(id=tx.id)
        self._apply_tx(record, tx, account_id, import_id)
        self.session.add(record)
        return True

    def _apply_tx(
        self,
        record: TransactionRecord,
        tx: Transaction,
        account_id: str,
        import_id: int,
    ) -> None:
        record.account_id = account_id
        record.date = tx.date
        from services.merchant_normalize import normalize_merchant_description

        record.description = normalize_merchant_description(tx.description, tx.source)
        record.amount = tx.amount
        record.type = tx.type
        record.source = tx.source
        record.category = tx.category
        record.category_source = tx.category_source
        record.tags = tx.tags
        record.raw = tx.raw
        record.balance = tx.balance
        record.cheque_number = tx.cheque_number
        record.import_id = import_id

    def list_accounts(self) -> list[Account]:
        return list(self.session.scalars(select(Account).order_by(Account.account_number)))

    def normalize_all_descriptions(self) -> int:
        from services.merchant_normalize import normalize_merchant_description

        updated = 0
        records = self.session.scalars(select(TransactionRecord)).all()
        for record in records:
            normalized = normalize_merchant_description(record.description, record.source)
            if normalized != record.description:
                record.description = normalized
                updated += 1
        if updated:
            self.session.commit()
        return updated

    def fetch_all_transactions(self) -> list[TransactionRecord]:
        return list(
            self.session.scalars(
                select(TransactionRecord).order_by(TransactionRecord.date, TransactionRecord.id)
            )
        )

    def fetch_transactions_between(
        self,
        start: date,
        end: date,
        *,
        account_id: str | None = None,
    ) -> list[TransactionRecord]:
        stmt = (
            select(TransactionRecord)
            .where(TransactionRecord.date >= start, TransactionRecord.date <= end)
            .order_by(TransactionRecord.date, TransactionRecord.id)
        )
        if account_id:
            stmt = stmt.where(TransactionRecord.account_id == account_id)
        return list(self.session.scalars(stmt))

    def accounts_by_id(self) -> dict[str, Account]:
        return {account.id: account for account in self.list_accounts()}

    def fetch_for_categorization(self, *, recategorize: bool = False) -> list[TransactionRecord]:
        records = self.fetch_all_transactions()
        if recategorize:
            return records
        return [record for record in records if not record.category]

    def set_category(
        self,
        transaction_id: str,
        category: str,
        category_source: str,
        *,
        audit_note: str | None = None,
    ) -> None:
        record = self.session.get(TransactionRecord, transaction_id)
        if record is None:
            return
        record.category = category
        record.category_source = category_source
        if audit_note:
            record.tags = _append_tag(record.tags, f"llm_audit:{audit_note[:200]}")

    def commit(self) -> None:
        self.session.commit()


def _append_tag(existing: str | None, tag: str) -> str:
    tags = [part.strip() for part in (existing or "").split(",") if part.strip()]
    if tag not in tags:
        tags.append(tag)
    return ",".join(tags)
