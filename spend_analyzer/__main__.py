from __future__ import annotations

import argparse
import sys
from pathlib import Path

from db.repository import TransactionRepository
from services.analytics import (
    budget_status,
    detect_anomalies,
    detect_recurring,
    export_transactions,
    format_amount,
    monthly_summary,
    parse_month,
    resolve_date_range,
    top_merchants,
)
from services.categorize_service import run_categorization
from services.dedupe_service import apply_dedupe_tags, find_cross_source_duplicates, tag_internal_transfers
from services.import_service import import_statement_file, import_statements_folder


def _print_folder_result(result) -> None:
    print(f"Imported {len(result.imported)} file(s), {result.total_inserted} new transaction(s)")
    for item in result.imported:
        print(f"  ✓ {item.file_name}: inserted {item.inserted}, skipped {item.skipped}")

    for skipped_path, chosen_path, reason in result.skipped_duplicate:
        print(f"  ⊘ {skipped_path.name} — {reason} (kept {chosen_path.name})")

    for skipped_path, reason in result.skipped_no_parser:
        print(f"  ⊘ {skipped_path.name} — {reason}")

    for path, message in result.errors:
        print(f"  ✗ {path.name}: {message}", file=sys.stderr)


def _cmd_import(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if not path.exists():
        print(f"Path not found: {path}", file=sys.stderr)
        return 1

    if path.is_dir():
        result = import_statements_folder(path, update_existing=args.update)
        _print_folder_result(result)
        return 1 if result.errors else 0

    result = import_statement_file(path, update_existing=args.update)
    print(f"Imported {path.name}")
    print(f"  Inserted: {result.inserted}")
    print(f"  Skipped (duplicates): {result.skipped}")
    if result.errors:
        print(f"  Errors: {len(result.errors)}")
        for err in result.errors[:5]:
            print(f"    - {err}")
    return 0


def _cmd_normalize(_: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        updated = repo.normalize_all_descriptions()
        print(f"Normalized {updated} transaction description(s)")
        return 0
    finally:
        repo.session.close()


def _cmd_categorize(args: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        result = run_categorization(
            repo,
            recategorize=args.recategorize,
            use_llm=args.use_llm,
            llm_model=args.model,
            llm_batch_size=args.batch_size,
        )
        print(
            f"Categorized: {result.rule_applied} by rules, "
            f"{result.llm_applied} by LLM"
        )
        if args.use_llm:
            print(
                f"  LLM failed/skipped: {result.llm_failed}, "
                f"low confidence: {result.llm_low_confidence}"
            )
        if result.unchanged:
            print(f"  Unchanged / still uncategorized: {result.unchanged}")
        return 0
    finally:
        repo.session.close()


def _cmd_dedupe(_: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        records = repo.fetch_all_transactions()
        transfer_tagged = tag_internal_transfers(records)
        groups = find_cross_source_duplicates(records)
        dedupe_result = apply_dedupe_tags(records, groups)
        repo.commit()
        print(f"Tagged {transfer_tagged} internal transfer(s)")
        print(f"Linked {len(dedupe_result.groups)} duplicate group(s), {dedupe_result.tagged} transaction(s) tagged")
        return 0
    finally:
        repo.session.close()


def _add_period_args(parser: argparse.ArgumentParser, *, require_period: bool = True) -> None:
    group = parser.add_mutually_exclusive_group(required=require_period)
    group.add_argument("--month", help="Calendar month (YYYY-MM)")
    group.add_argument("--from", dest="from_date", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--to", dest="to_date", help="End date (YYYY-MM-DD, required with --from)")


def _cmd_summary(args: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        month = resolve_date_range(
            month=args.month,
            from_date=args.from_date,
            to_date=args.to_date,
        )
        records = repo.fetch_transactions_between(month.start, month.end)
        accounts = repo.accounts_by_id()
        summary = monthly_summary(records, accounts, month)

        print(f"Summary for {month.label}")
        print(f"  Transactions: {summary.transaction_count}")
        print(f"  Total in:     {format_amount(summary.total_in)}")
        print(f"  Total out:    {format_amount(summary.total_out)}")
        print(f"  Net:          {format_amount(summary.net)}")
        print(f"  Spend:        {format_amount(summary.spend)}  (excludes transfers, income, duplicates)")

        if summary.by_category:
            print("\n  By category:")
            for category, amount in sorted(summary.by_category.items(), key=lambda item: -item[1]):
                print(f"    {category:16} {format_amount(amount)}")

        if summary.by_account:
            print("\n  By account (spend):")
            for account, amount in sorted(summary.by_account.items(), key=lambda item: -item[1]):
                print(f"    {account:32} {format_amount(amount)}")

        if args.show_recurring:
            patterns = detect_recurring(repo.fetch_all_transactions())
            if patterns:
                print("\n  Recurring (detected):")
                for pattern in patterns[:10]:
                    print(
                        f"    {pattern.merchant[:40]:40} ~{format_amount(pattern.typical_amount)} "
                        f"×{pattern.count} in {', '.join(pattern.months)}"
                    )

        if args.show_anomalies:
            anomalies = detect_anomalies(records, month)
            if anomalies:
                print("\n  Anomalies:")
                for item in anomalies[:10]:
                    print(
                        f"    {item.date} {format_amount(item.amount)} {item.category} "
                        f"{item.description[:40]} — {item.reason}"
                    )

        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        repo.session.close()


def _cmd_budget_status(args: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        month = parse_month(args.month)
        records = repo.fetch_transactions_between(month.start, month.end)
        lines = budget_status(records, month)

        print(f"Budget status for {month.label}")
        if not lines:
            print("  No budgets defined in config/categories.yaml")
            return 0

        for line in lines:
            if line.budget <= 0:
                print(f"  {line.category:16} spent {format_amount(line.spent)} (no budget set)")
                continue
            status = "OK" if line.remaining >= 0 else "OVER"
            print(
                f"  {line.category:16} {format_amount(line.spent):>12} / {format_amount(line.budget):>12} "
                f"({line.percent_used:5.1f}%) {status}"
            )
        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        repo.session.close()


def _cmd_merchants(args: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        month = resolve_date_range(
            month=args.month,
            from_date=args.from_date,
            to_date=args.to_date,
        )
        records = repo.fetch_transactions_between(month.start, month.end)
        merchants = top_merchants(records, month, limit=args.top)

        print(f"Top merchants for {month.label}")
        for index, item in enumerate(merchants, start=1):
            print(f"  {index:2}. {item.merchant[:50]:50} {format_amount(item.amount):>12}  ({item.count} tx)")
        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        repo.session.close()


def _cmd_export(args: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        period = resolve_date_range(
            month=args.month,
            from_date=args.from_date,
            to_date=args.to_date,
        )
        start = period.start
        end = period.end
        records = repo.fetch_all_transactions()
        accounts = repo.accounts_by_id()
        output = Path(args.output)
        count = export_transactions(
            records,
            accounts,
            start=start,
            end=end,
            fmt=args.format,
            output=output,
        )
        print(f"Exported {count} transaction(s) to {output}")
        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        repo.session.close()


def _cmd_list_accounts(_: argparse.Namespace) -> int:
    repo = TransactionRepository.from_path()
    try:
        accounts = repo.list_accounts()
        if not accounts:
            print("No accounts in database yet.")
            return 0
        for account in accounts:
            name = account.account_name or "—"
            print(f"{account.account_number}  {account.bank}  {name}")
        return 0
    finally:
        repo.session.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spend_analyzer")
    subparsers = parser.add_subparsers(dest="command", required=True)

    import_parser = subparsers.add_parser(
        "import",
        help="Import statement file(s); pass a folder to scan statements/",
    )
    import_parser.add_argument(
        "path",
        help="Statement file or folder (e.g. statements/)",
    )
    import_parser.add_argument(
        "--update",
        action="store_true",
        help="Update existing transactions on id match (default: skip duplicates)",
    )
    import_parser.set_defaults(func=_cmd_import)

    list_parser = subparsers.add_parser("list-accounts", help="List imported accounts")
    list_parser.set_defaults(func=_cmd_list_accounts)

    normalize_parser = subparsers.add_parser(
        "normalize",
        help="Normalize merchant names on all stored transactions",
    )
    normalize_parser.set_defaults(func=_cmd_normalize)

    categorize_parser = subparsers.add_parser(
        "categorize",
        help="Apply rule-based (and optional LLM) categorization",
    )
    categorize_parser.add_argument(
        "--recategorize",
        action="store_true",
        help="Re-run categorization on all transactions",
    )
    categorize_parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Use local Ollama for uncategorized rows (or set USE_LLM_CATEGORIZATION=true)",
    )
    categorize_parser.add_argument(
        "--model",
        default=None,
        help="Ollama model name (default: OLLAMA_MODEL or devstral-2)",
    )
    categorize_parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="LLM batch size (default: LLM_CATEGORIZE_BATCH_SIZE env or 10)",
    )
    categorize_parser.set_defaults(func=_cmd_categorize)

    dedupe_parser = subparsers.add_parser(
        "dedupe",
        help="Tag cross-source duplicates and internal transfers",
    )
    dedupe_parser.set_defaults(func=_cmd_dedupe)

    summary_parser = subparsers.add_parser("summary", help="Monthly spending summary")
    _add_period_args(summary_parser)
    summary_parser.add_argument(
        "--recurring",
        action="store_true",
        dest="show_recurring",
        help="Include recurring payment hints",
    )
    summary_parser.add_argument(
        "--anomalies",
        action="store_true",
        dest="show_anomalies",
        help="Flag unusually large transactions",
    )
    summary_parser.set_defaults(func=_cmd_summary)

    budget_parser = subparsers.add_parser(
        "budget-status",
        help="Compare spend to budgets in config/categories.yaml",
    )
    budget_parser.add_argument("--month", required=True, help="Calendar month (YYYY-MM)")
    budget_parser.set_defaults(func=_cmd_budget_status)

    merchants_parser = subparsers.add_parser("merchants", help="Top merchants by spend")
    _add_period_args(merchants_parser)
    merchants_parser.add_argument("--top", type=int, default=10, help="Number of merchants to show")
    merchants_parser.set_defaults(func=_cmd_merchants)

    export_parser = subparsers.add_parser("export", help="Export transactions to CSV or JSON")
    _add_period_args(export_parser)
    export_parser.add_argument(
        "--format",
        choices=["csv", "json"],
        default="csv",
        help="Output format (default: csv)",
    )
    export_parser.add_argument(
        "-o",
        "--output",
        required=True,
        help="Output file path",
    )
    export_parser.set_defaults(func=_cmd_export)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
