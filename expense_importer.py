#!/usr/bin/env python3
"""
Monthly Expense Importer

Reads bank/credit card statements (Excel), fetches Notion context, and writes
classified transactions to a Notion database.

Subcommands:
  parse          Parse an Excel file and output transactions as JSON
  fetch-context  Fetch recent Notion transactions for classification context
  write          Write agent-classified transactions to Notion

Classification is performed by the Windsurf agent (Cascade), not by an API call.
"""

import argparse
import json
import os
import sys
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from notion_client import Client as NotionClient
from openpyxl import load_workbook

# ─── Configuration ────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

NOTION_API_TOKEN = os.getenv("NOTION_API_TOKEN")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID")

VALID_CATEGORIES = [
    "Housing",
    "Utilities",
    "Subscriptions — Productivity",
    "Subscriptions — Entertainment",
    "Groceries",
    "Transport",
    "Childcare",
    "Eating out",
    "Health",
    "Shopping",
    "Leisure & hobbies",
    "Education",
    "Other",
]

SIMILARITY_THRESHOLD = 0.85

CREDIT_CARD_PAYMENT_PATTERNS = [
    "pagamento cartao de credito",
    "pagamento cartão de crédito",
    "pag cartao credito",
    "vis pagamento",
]


# ─── Folder → Instrument / Account mapping ────────────────────────────────────

def derive_instrument_account(file_path: str) -> tuple[str, str]:
    """Derive Instrument and Account from the file path."""
    path = Path(file_path).resolve()
    parts = path.parts

    try:
        idx = parts.index("monthly_spend")
    except ValueError:
        raise ValueError(
            f"File path must be under 'monthly_spend/' directory: {file_path}"
        )

    instrument_folder = parts[idx + 1]  # bank or credit_card
    account_folder = parts[idx + 2]     # personal or shared

    instrument_map = {"bank": "Account", "credit_card": "Credit Card"}
    account_map = {"personal": "Personal", "shared": "Shared"}

    instrument = instrument_map.get(instrument_folder)
    account = account_map.get(account_folder)

    if not instrument or not account:
        raise ValueError(
            f"Cannot derive Instrument/Account from path. "
            f"Expected monthly_spend/{{bank|credit_card}}/{{personal|shared}}/file.xlsx, "
            f"got: {file_path}"
        )

    return instrument, account


# ─── Excel Parsing ────────────────────────────────────────────────────────────

def parse_excel(file_path: str, instrument: str = "") -> list[dict]:
    """Parse Activobank Excel export and return expense transactions."""
    wb = load_workbook(file_path, data_only=True)
    ws = wb.active

    # Find header row by scanning for "Data Valor"
    header_row = None
    col_indices = {}

    for row_idx in range(1, min(ws.max_row + 1, 15)):
        for col_idx in range(1, ws.max_column + 1):
            cell_value = ws.cell(row=row_idx, column=col_idx).value
            if cell_value and str(cell_value).strip() == "Data Valor":
                header_row = row_idx
                break
        if header_row:
            break

    if not header_row:
        # Fallback: assume headers at row 7, data at row 8
        # Typical Activobank: col1=Data Lanc., col2=Data Valor, col3=Descrição, col4=Valor
        print("  ⚠ Could not find header row. Using default positions (row 8+).",
              file=sys.stderr)
        header_row = 7
        col_indices = {"Data Valor": 2, "Descrição": 3, "Valor": 4}
    else:
        # Map column names to indices from the discovered header row
        for col_idx in range(1, ws.max_column + 1):
            cell_value = ws.cell(row=header_row, column=col_idx).value
            if cell_value:
                col_name = str(cell_value).strip()
                if col_name in ("Data Valor", "Descrição", "Valor"):
                    col_indices[col_name] = col_idx

    required = {"Data Valor", "Descrição", "Valor"}
    missing = required - set(col_indices.keys())
    if missing:
        raise ValueError(f"Missing required columns in Excel: {missing}")

    transactions = []
    data_start = header_row + 1

    for row_idx in range(data_start, ws.max_row + 1):
        date_val = ws.cell(row=row_idx, column=col_indices["Data Valor"]).value
        desc_val = ws.cell(row=row_idx, column=col_indices["Descrição"]).value
        amount_val = ws.cell(row=row_idx, column=col_indices["Valor"]).value

        # Skip empty rows
        if not desc_val or amount_val is None:
            continue

        # Parse amount
        try:
            amount = float(amount_val)
        except (ValueError, TypeError):
            continue

        desc_lower = str(desc_val).lower()

        if instrument == "Credit Card":
            # For credit cards: expenses are positive, negative = card payment (skip)
            if amount <= 0:
                continue
        else:
            # For bank accounts: expenses are negative, positive = income/return (skip)
            if amount >= 0:
                continue
            # Also skip credit card payment rows (already tracked via credit card file)
            if any(p in desc_lower for p in CREDIT_CARD_PAYMENT_PATTERNS):
                continue

        # Convert to positive
        amount = abs(amount)

        # Parse date
        if isinstance(date_val, datetime):
            parsed_date = date_val.date()
        elif isinstance(date_val, date):
            parsed_date = date_val
        elif isinstance(date_val, str):
            parsed_date = None
            for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
                try:
                    parsed_date = datetime.strptime(date_val.strip(), fmt).date()
                    break
                except ValueError:
                    continue
            if parsed_date is None:
                print(f"  ⚠ Could not parse date '{date_val}' in row {row_idx}, skipping.",
                      file=sys.stderr)
                continue
        else:
            print(f"  ⚠ Unexpected date type in row {row_idx}: {type(date_val)}, skipping.",
                  file=sys.stderr)
            continue

        transactions.append({
            "date": parsed_date.isoformat(),
            "name": str(desc_val).strip(),
            "amount": round(amount, 2),
        })

    wb.close()
    return transactions


# ─── Notion Helpers ───────────────────────────────────────────────────────────

def _require_notion_config():
    """Validate Notion configuration is present."""
    missing = []
    if not NOTION_API_TOKEN:
        missing.append("NOTION_API_TOKEN")
    if not NOTION_DATABASE_ID:
        missing.append("NOTION_DATABASE_ID")
    if missing:
        print(f"❌ Missing configuration: {', '.join(missing)}", file=sys.stderr)
        print("  Set these in .env or as environment variables.", file=sys.stderr)
        sys.exit(1)


def fetch_recent_notion_transactions(
    notion: NotionClient, db_id: str, limit: int = 200
) -> list[dict]:
    """Fetch the most recent transactions from the Notion database."""
    results = []
    has_more = True
    start_cursor = None

    while has_more and len(results) < limit:
        page_size = min(100, limit - len(results))
        query_params = {
            "database_id": db_id,
            "page_size": page_size,
            "sorts": [{"property": "Date", "direction": "descending"}],
        }
        if start_cursor:
            query_params["start_cursor"] = start_cursor

        response = notion.databases.query(**query_params)

        for page in response["results"]:
            props = page["properties"]

            # Extract Name (title)
            name = ""
            title_prop = props.get("Name", {})
            if title_prop.get("title"):
                name = title_prop["title"][0]["plain_text"] if title_prop["title"] else ""

            # Extract Date
            tx_date = None
            date_prop = props.get("Date", {})
            if date_prop.get("date"):
                tx_date = date_prop["date"]["start"]

            # Extract Amount
            amount = None
            amount_prop = props.get("Amount", {})
            if amount_prop.get("number") is not None:
                amount = amount_prop["number"]

            # Extract Category
            category = None
            cat_prop = props.get("Category", {})
            if cat_prop.get("select"):
                category = cat_prop["select"]["name"]

            # Extract Notes
            notes = ""
            notes_prop = props.get("Notes", {})
            if notes_prop.get("rich_text"):
                notes = notes_prop["rich_text"][0]["plain_text"] if notes_prop["rich_text"] else ""

            tx = {
                "name": name,
                "date": tx_date,
                "amount": amount,
                "category": category,
            }
            if notes:
                tx["notes"] = notes
            results.append(tx)

        has_more = response.get("has_more", False)
        start_cursor = response.get("next_cursor")

    return results


def find_similar_category(
    description: str, existing_transactions: list[dict]
) -> Optional[str]:
    """Find a category from existing transactions with a similar description."""
    best_ratio = 0.0
    best_category = None
    desc_lower = description.lower()

    for tx in existing_transactions:
        if not tx.get("name") or not tx.get("category"):
            continue
        ratio = SequenceMatcher(None, desc_lower, tx["name"].lower()).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_category = tx["category"]

    if best_ratio >= SIMILARITY_THRESHOLD:
        return best_category
    return None


def check_duplicate(
    existing_transactions: list[dict],
    tx_date_str: str,
    amount: float,
    name: str,
) -> bool:
    """Check if a transaction with the same date, amount, and name already exists."""
    for tx in existing_transactions:
        if (
            tx.get("date") == tx_date_str
            and tx.get("amount") is not None
            and abs(tx["amount"] - amount) < 0.01
            and tx.get("name", "").strip().lower() == name.strip().lower()
        ):
            return True
    return False


def write_to_notion(
    notion: NotionClient,
    db_id: str,
    name: str,
    tx_date_str: str,
    amount: float,
    category: str,
    account: str,
    instrument: str,
    notes: str = "",
) -> None:
    """Write a single transaction as a new page in the Notion database."""
    properties = {
        "Name": {"title": [{"text": {"content": name}}]},
        "Date": {"date": {"start": tx_date_str}},
        "Amount": {"number": amount},
        "Category": {"select": {"name": category}},
        "Account": {"select": {"name": account}},
        "Instrument": {"select": {"name": instrument}},
    }

    if notes:
        properties["Notes"] = {"rich_text": [{"text": {"content": notes}}]}

    notion.pages.create(parent={"database_id": db_id}, properties=properties)


# ─── Period normalisation ─────────────────────────────────────────────────────

MONTH_NAMES = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04",
    "may": "05", "jun": "06", "jul": "07", "aug": "08",
    "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}

INSTRUMENT_FOLDERS = ["bank", "credit_card"]
ACCOUNT_FOLDERS = ["personal", "shared"]


def normalise_period(raw: str) -> Optional[str]:
    """Convert informal period strings to MM_YY filename stem.

    Accepts: '03_26', '03_2026', 'Mar 2026', 'March 26', 'feb26', '2_26', etc.
    Returns: 'MM_YY' string or None if unparseable.
    """
    import re
    raw = raw.strip().lower().replace("-", "_").replace("/", "_")

    # Already MM_YY or MM_YYYY
    m = re.fullmatch(r'(\d{1,2})_(\d{2}(?:\d{2})?)', raw)
    if m:
        mm = m.group(1).zfill(2)
        yy = m.group(2)[-2:]
        return f"{mm}_{yy}"

    # Named month: 'mar 2026', 'march 26', 'feb26'
    m = re.match(r'([a-z]{3,})[\s_]*(\d{2,4})', raw)
    if m:
        abbr = m.group(1)[:3]
        mm = MONTH_NAMES.get(abbr)
        if mm:
            yy = m.group(2)[-2:]
            return f"{mm}_{yy}"

    return None


# ─── Subcommand: scan ─────────────────────────────────────────────────────────

def cmd_scan(args):
    """Discover Excel files for a period across account folders."""
    period = normalise_period(args.period)
    if not period:
        print(
            f"❌ Could not parse period: '{args.period}'. "
            "Try formats like '03_26', 'Mar 2026', or 'march 26'.",
            file=sys.stderr,
        )
        sys.exit(1)

    instrument_filter = (args.instrument or "").lower().replace(" ", "_").replace("credit card", "credit_card")
    account_filter = (args.account or "").lower()

    results = []
    for inst in INSTRUMENT_FOLDERS:
        if instrument_filter and inst != instrument_filter:
            continue
        for acct in ACCOUNT_FOLDERS:
            if account_filter and acct != account_filter:
                continue
            candidate = BASE_DIR / "monthly_spend" / inst / acct / f"{period}.xlsx"
            if candidate.exists():
                results.append({
                    "file": str(candidate),
                    "instrument": {"bank": "Account", "credit_card": "Credit Card"}[inst],
                    "account": acct.capitalize(),
                    "period": period,
                })

    if not results:
        msg = f"❌ No files found for period '{period}'"
        if instrument_filter:
            msg += f" (instrument={instrument_filter})"
        if account_filter:
            msg += f" (account={account_filter})"
        print(msg, file=sys.stderr)
        sys.exit(1)

    print(json.dumps({"period": period, "found": len(results), "files": results}, indent=2, ensure_ascii=False))


# ─── Subcommand: parse ────────────────────────────────────────────────────────

def cmd_parse(args):
    """Parse an Excel file and output JSON with transactions + metadata."""
    file_path = args.file_path
    path = Path(file_path)
    if not path.is_absolute():
        path = BASE_DIR / path
    path = path.resolve()

    if not path.exists():
        print(f"❌ File not found: {path}", file=sys.stderr)
        sys.exit(1)
    if path.suffix.lower() != ".xlsx":
        print(f"❌ Expected .xlsx file, got: {path.suffix}", file=sys.stderr)
        sys.exit(1)

    instrument, account = derive_instrument_account(str(path))
    transactions = parse_excel(str(path), instrument=instrument)

    output = {
        "file": str(path),
        "instrument": instrument,
        "account": account,
        "transaction_count": len(transactions),
        "transactions": transactions,
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))


# ─── Subcommand: fetch-context ───────────────────────────────────────────────

def cmd_fetch_context(args):
    """Fetch recent Notion transactions and output JSON."""
    _require_notion_config()
    notion = NotionClient(auth=NOTION_API_TOKEN)
    existing = fetch_recent_notion_transactions(notion, NOTION_DATABASE_ID, limit=200)

    output = {
        "existing_count": len(existing),
        "transactions": existing,
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))


# ─── Subcommand: write ───────────────────────────────────────────────────────

def cmd_write(args):
    """Read a classified-transactions JSON file and write to Notion.

    Expected JSON format:
    {
      "instrument": "Account",
      "account": "Personal",
      "transactions": [
        {
          "date": "2026-03-15",
          "name": "PINGO DOCE LISBOA",
          "amount": 45.67,
          "category": "Groceries",
          "notes": ""
        },
        ...
      ]
    }
    """
    _require_notion_config()

    json_path = Path(args.classified_json)
    if not json_path.is_absolute():
        json_path = BASE_DIR / json_path
    json_path = json_path.resolve()

    if not json_path.exists():
        print(f"❌ JSON file not found: {json_path}", file=sys.stderr)
        sys.exit(1)

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    instrument = data["instrument"]
    account = data["account"]
    transactions = data["transactions"]

    # Validate categories
    for tx in transactions:
        cat = tx.get("category", "")
        if cat not in VALID_CATEGORIES:
            print(f"⚠ Unknown category '{cat}' for '{tx['name']}', setting to 'Other'.",
                  file=sys.stderr)
            tx["category"] = "Other"
            tx["notes"] = tx.get("notes", "") or "Auto-classified as Other — please review"

    # Fetch existing for duplicate checking
    notion = NotionClient(auth=NOTION_API_TOKEN)
    print("🔍 Fetching existing transactions for duplicate check...", file=sys.stderr)
    existing = fetch_recent_notion_transactions(notion, NOTION_DATABASE_ID, limit=200)

    written = 0
    skipped_duplicates = 0
    flagged_other = 0

    print(f"\n📝 Writing {len(transactions)} transactions to Notion...\n", file=sys.stderr)

    for i, tx in enumerate(transactions, 1):
        label = tx["name"][:50]
        prefix = f"  [{i:3d}/{len(transactions)}] {label:50s}"

        # Check duplicate
        if check_duplicate(existing, tx["date"], tx["amount"], tx["name"]):
            print(f"{prefix} → SKIPPED (duplicate)", file=sys.stderr)
            skipped_duplicates += 1
            continue

        category = tx["category"]
        notes = tx.get("notes", "")

        if category == "Other" or not category:
            flagged_other += 1

        write_to_notion(
            notion,
            NOTION_DATABASE_ID,
            name=tx["name"],
            tx_date_str=tx["date"],
            amount=tx["amount"],
            category=category,
            account=account,
            instrument=instrument,
            notes=notes,
        )

        print(f"{prefix} → {category}", file=sys.stderr)

        # Track for duplicate detection within the same batch
        existing.append({
            "name": tx["name"],
            "date": tx["date"],
            "amount": tx["amount"],
            "category": category,
        })

        written += 1

    # Summary (to stdout as JSON for the agent to read)
    summary = {
        "written": written,
        "duplicates": skipped_duplicates,
        "flagged_other": flagged_other,
        "total": len(transactions),
    }

    print(f"\n{'=' * 60}", file=sys.stderr)
    print(f"✅ Done!", file=sys.stderr)
    print(f"   Written:    {written}", file=sys.stderr)
    print(f"   Duplicates: {skipped_duplicates}", file=sys.stderr)
    print(f"   Flagged:    {flagged_other} (classified as Other)", file=sys.stderr)
    print(f"{'=' * 60}\n", file=sys.stderr)

    print(json.dumps(summary, indent=2))

    json_path.unlink()


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Monthly Expense Importer — parse, classify (via agent), write to Notion"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # scan
    p_scan = subparsers.add_parser(
        "scan",
        help="Discover Excel files for a period (e.g. '03_26', 'Mar 2026')",
    )
    p_scan.add_argument("period", help="Period string, e.g. '03_26', 'Mar 2026', 'march 26'")
    p_scan.add_argument("--instrument", help="Filter: bank or credit_card", default="")
    p_scan.add_argument("--account", help="Filter: personal or shared", default="")
    p_scan.set_defaults(func=cmd_scan)

    # parse
    p_parse = subparsers.add_parser(
        "parse",
        help="Parse an Excel file and output transactions as JSON",
    )
    p_parse.add_argument("file_path", help="Path to the .xlsx file")
    p_parse.set_defaults(func=cmd_parse)

    # fetch-context
    p_fetch = subparsers.add_parser(
        "fetch-context",
        help="Fetch recent Notion transactions for classification context",
    )
    p_fetch.set_defaults(func=cmd_fetch_context)

    # write
    p_write = subparsers.add_parser(
        "write",
        help="Write classified transactions to Notion from a JSON file",
    )
    p_write.add_argument(
        "classified_json",
        help="Path to the JSON file with classified transactions",
    )
    p_write.set_defaults(func=cmd_write)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
