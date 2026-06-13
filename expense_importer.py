#!/usr/bin/env python3
"""
Monthly Expense Importer

Reads bank/credit card statements (Excel), fetches Obsidian context, and writes
classified transactions as markdown notes to an Obsidian vault.

Subcommands:
  scan           Discover Excel files for a period
  parse          Parse an Excel file and output transactions as JSON
  fetch-context  Fetch recent Obsidian transactions for classification context
  write          Write agent-classified transactions to the Obsidian vault
"""

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from openpyxl import load_workbook

# ─── Configuration ────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

OBSIDIAN_VAULT_PATH = Path(
    os.getenv("OBSIDIAN_VAULT_PATH", str(Path.home() / "repos" / "viajante_vault"))
)
OBSIDIAN_EXPENSES_FOLDER = os.getenv("OBSIDIAN_EXPENSES_FOLDER", "02-Personal/Areas/PFM/Expenses")

VALID_CATEGORIES = [
    "Housing",
    "Utilities",
    "Subscriptions — Productivity",
    "Subscriptions — Entertainment",
    "Groceries",
    "Transport",
    "Childcare",
    "Eating out",
    "Health & Care",
    "Shopping",
    "Leisure & hobbies",
    "Education",
    "Other",
]

CREDIT_CARD_PAYMENT_PATTERNS = [
    "pagamento cartao de credito",
    "pagamento cartão de crédito",
    "pag cartao credito",
    "vis pagamento",
]

TABLE_HEADERS = ["date", "name", "amount", "category", "notes"]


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

    instrument_folder = parts[idx + 1]
    account_folder = parts[idx + 2]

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

    header_row = None
    col_indices = {}

    # Recognise either format's anchor column as the header trigger
    HEADER_ANCHORS = {"Data Valor", "Estabelecimento"}
    ALL_KNOWN_COLS = {"Data Valor", "Descrição", "Valor", "Data", "Estabelecimento", "Valor (€)"}

    for row_idx in range(1, min(ws.max_row + 1, 15)):
        for col_idx in range(1, ws.max_column + 1):
            cell_value = ws.cell(row=row_idx, column=col_idx).value
            if cell_value and str(cell_value).strip() in HEADER_ANCHORS:
                header_row = row_idx
                break
        if header_row:
            break

    if not header_row:
        print("  ⚠ Could not find header row. Using default positions (row 8+).",
              file=sys.stderr)
        header_row = 7
        col_indices = {"Data Valor": 2, "Descrição": 3, "Valor": 4}
    else:
        for col_idx in range(1, ws.max_column + 1):
            cell_value = ws.cell(row=header_row, column=col_idx).value
            if cell_value:
                col_name = str(cell_value).strip()
                if col_name in ALL_KNOWN_COLS:
                    col_indices[col_name] = col_idx

    # Pluxee meal card format has "Estabelecimento"; otherwise standard Activobank
    if "Estabelecimento" in col_indices:
        date_key, desc_key, amount_key = "Data", "Estabelecimento", "Valor (€)"
        required = {"Data", "Estabelecimento", "Valor (€)"}
    else:
        date_key, desc_key, amount_key = "Data Valor", "Descrição", "Valor"
        required = {"Data Valor", "Descrição", "Valor"}

    missing = required - set(col_indices.keys())
    if missing:
        raise ValueError(f"Missing required columns in Excel: {missing}")

    transactions = []
    data_start = header_row + 1

    for row_idx in range(data_start, ws.max_row + 1):
        date_val = ws.cell(row=row_idx, column=col_indices[date_key]).value
        desc_val = ws.cell(row=row_idx, column=col_indices[desc_key]).value
        amount_val = ws.cell(row=row_idx, column=col_indices[amount_key]).value

        if not desc_val or amount_val is None:
            continue

        try:
            amount = float(amount_val)
        except (ValueError, TypeError):
            continue

        desc_lower = str(desc_val).lower()

        if instrument == "Credit Card":
            if amount <= 0:
                continue
        else:
            if amount >= 0:
                continue
            if any(p in desc_lower for p in CREDIT_CARD_PAYMENT_PATTERNS):
                continue

        amount = abs(amount)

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


# ─── PDF Parsing ──────────────────────────────────────────────────────────────

def _parse_pdf_cc(lines: list[str]) -> list[dict]:
    """Parse an Activobank credit card PDF statement.

    Format: full YYYY/MM/DD dates, Débito/Crédito columns, no running balance.
    Balance check uses 'Total a Pagar' from the statement summary.
    """
    NUMBER_RE = re.compile(r'\d{1,3}(?: \d{3})*\.\d{2}')
    DATE_RE = re.compile(r'^(\d{4}/\d{2}/\d{2})\s+(\d{4}/\d{2}/\d{2})\s+(.*)')

    # Find "Total a Pagar" for reconciliation
    total_a_pagar = None
    for line in lines:
        if "Total a Pagar" in line:
            nums = NUMBER_RE.findall(line)
            if nums:
                total_a_pagar = float(nums[-1].replace(" ", ""))
                break

    in_transactions = False
    transactions = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if "DETALHE DOS MOVIMENTOS" in stripped:
            in_transactions = True
            continue

        if not in_transactions:
            continue

        m = DATE_RE.match(stripped)
        if not m:
            continue

        value_date = m.group(2).replace("/", "-")  # YYYY-MM-DD
        rest = m.group(3).strip()

        nums = NUMBER_RE.findall(rest)
        if not nums:
            continue

        amount = float(nums[-1].replace(" ", ""))

        last_num = list(NUMBER_RE.finditer(rest))[-1]
        desc = re.sub(r'\s+', ' ', rest[:last_num.start()]).strip()
        if not desc:
            continue

        if any(p in desc.lower() for p in CREDIT_CARD_PAYMENT_PATTERNS):
            continue

        transactions.append({
            "date": value_date,
            "name": desc,
            "amount": round(amount, 2),
        })

    if total_a_pagar is not None:
        parsed_total = round(sum(t["amount"] for t in transactions), 2)
        if abs(parsed_total - total_a_pagar) > 0.01:
            print(
                f"  ⚠ Balance mismatch: parsed total €{parsed_total:.2f} "
                f"≠ Total a Pagar €{total_a_pagar:.2f}. Some transactions may be missing.",
                file=sys.stderr,
            )
        else:
            print(f"  ✓ Balance reconciled: €{total_a_pagar:.2f}", file=sys.stderr)

    return transactions


def parse_pdf(file_path: str, instrument: str = "") -> list[dict]:
    """Parse Activobank PDF statement and return expense transactions.

    Dispatches to the bank-account or credit-card parser based on instrument.
    Both use pdftotext -layout to preserve column positions.
    """
    try:
        result = subprocess.run(
            ["pdftotext", "-layout", file_path, "-"],
            capture_output=True, text=True, check=True,
        )
    except FileNotFoundError:
        raise RuntimeError("pdftotext not found. Install poppler: brew install poppler")

    lines = result.stdout.splitlines()

    if instrument == "Credit Card":
        return _parse_pdf_cc(lines)

    # ── Bank account statement ────────────────────────────────────────────────

    # Year from "EXTRATO DE YYYY/MM/DD A ..."
    year = None
    for line in lines:
        m = re.search(r'EXTRATO DE (\d{4})/\d{2}/\d{2}', line)
        if m:
            year = m.group(1)
            break
    if not year:
        raise ValueError("Could not find 'EXTRATO DE YYYY/MM/DD' in PDF")

    NUMBER_RE = re.compile(r'\d{1,3}(?: \d{3})*\.\d{2}')
    DATE_RE = re.compile(r'^(\d{1,2})\.(\d{2})\s+(\d{1,2})\.(\d{2})\s+(.*)')
    STOP_MARKERS = {"SALDO FINAL", "SALDO DISPONIVEL", "ULTRAPASSAGEM"}
    SKIP_MARKERS = {"A TRANSPORTAR", "TRANSPORTE"}

    in_transactions = False
    prev_balance = None
    saldo_final = None
    transactions = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if "SALDO INICIAL" in stripped:
            nums = NUMBER_RE.findall(stripped)
            if nums:
                prev_balance = float(nums[-1].replace(" ", ""))
            in_transactions = True
            continue

        if not in_transactions:
            continue

        if any(m in stripped for m in STOP_MARKERS):
            if "SALDO FINAL" in stripped:
                nums = NUMBER_RE.findall(stripped)
                if nums:
                    saldo_final = float(nums[-1].replace(" ", ""))
            break
        if any(m in stripped for m in SKIP_MARKERS):
            continue

        m = DATE_RE.match(stripped)
        if not m:
            continue

        value_month = int(m.group(3))
        value_day = int(m.group(4))
        rest = m.group(5)

        nums = NUMBER_RE.findall(rest)
        if len(nums) < 2:
            continue

        new_balance = float(nums[-1].replace(" ", ""))
        amount = float(nums[-2].replace(" ", ""))

        is_credit = prev_balance is not None and round(new_balance - prev_balance, 2) > 0
        prev_balance = new_balance

        if is_credit:
            continue

        first_num = NUMBER_RE.search(rest)
        desc = re.sub(r'\s+', ' ', rest[:first_num.start()]).strip() if first_num else rest.strip()
        if not desc:
            continue

        if any(p in desc.lower() for p in CREDIT_CARD_PAYMENT_PATTERNS):
            continue

        transactions.append({
            "date": date(int(year), value_month, value_day).isoformat(),
            "name": desc,
            "amount": round(amount, 2),
        })

    if saldo_final is not None and prev_balance is not None:
        if abs(saldo_final - prev_balance) > 0.01:
            print(
                f"  ⚠ Balance mismatch: last parsed balance €{prev_balance:.2f} "
                f"≠ SALDO FINAL €{saldo_final:.2f}. Some transactions may be missing.",
                file=sys.stderr,
            )
        else:
            print(f"  ✓ Balance reconciled: €{saldo_final:.2f}", file=sys.stderr)

    return transactions


# ─── Obsidian Helpers ─────────────────────────────────────────────────────────

def _expenses_dir() -> Path:
    d = OBSIDIAN_VAULT_PATH / OBSIDIAN_EXPENSES_FOLDER
    d.mkdir(parents=True, exist_ok=True)
    return d


def _monthly_note_path(year_month: str, instrument: str, account: str) -> Path:
    """Return the path for a monthly expense note, e.g. 2026-03_Account_Personal.md"""
    filename = f"{year_month}_{instrument.replace(' ', '_')}_{account}.md"
    return _expenses_dir() / filename


def _parse_markdown_table(content: str) -> list[dict]:
    """Extract transaction rows from the markdown table in a monthly note."""
    transactions = []
    headers = None

    for line in content.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if headers is None:
            headers = cells
            continue
        if all(set(c) <= set("- ") for c in cells):
            continue
        if len(cells) != len(headers):
            continue
        row = dict(zip(headers, cells))
        try:
            amount = float(row.get("amount", ""))
        except ValueError:
            amount = None
        transactions.append({
            "name": row.get("name", ""),
            "date": row.get("date", ""),
            "amount": amount,
            "category": row.get("category", ""),
            "notes": row.get("notes", ""),
        })

    return transactions


def _format_markdown_table(transactions: list[dict]) -> str:
    """Render a list of transaction dicts as a markdown table."""
    sep = "| " + " | ".join("---" for _ in TABLE_HEADERS) + " |"
    header = "| " + " | ".join(TABLE_HEADERS) + " |"
    rows = [header, sep]
    for tx in transactions:
        cells = [
            str(tx.get("date", "")),
            str(tx.get("name", "")),
            str(tx.get("amount", "")),
            str(tx.get("category", "")),
            str(tx.get("notes", "")),
        ]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


def _build_note(year_month: str, instrument: str, account: str, transactions: list[dict]) -> str:
    """Render a complete monthly note with frontmatter and a transaction table."""
    frontmatter = (
        f"---\n"
        f"period: {year_month}\n"
        f"instrument: {instrument}\n"
        f"account: {account}\n"
        f"---\n"
    )
    return frontmatter + "\n" + _format_markdown_table(transactions) + "\n"


def write_monthly_note(
    year_month: str,
    instrument: str,
    account: str,
    new_transactions: list[dict],
) -> tuple[int, int]:
    """Write new transactions into the monthly note, skipping duplicates.

    Returns (written_count, duplicate_count).
    """
    path = _monthly_note_path(year_month, instrument, account)

    existing = []
    if path.exists():
        existing = _parse_markdown_table(path.read_text(encoding="utf-8"))

    written = 0
    skipped = 0
    to_add = []

    for tx in new_transactions:
        if check_duplicate(existing + to_add, tx["date"], tx["amount"], tx["name"]):
            skipped += 1
        else:
            to_add.append(tx)
            written += 1

    if to_add:
        all_transactions = sorted(existing + to_add, key=lambda t: t["date"])
        path.write_text(_build_note(year_month, instrument, account, all_transactions), encoding="utf-8")

    return written, skipped


def fetch_merchant_categories() -> list[dict]:
    """Read all expense notes and return one {name, category} entry per unique merchant.

    Files are read most-recent-first so the first occurrence of each merchant name
    is always the most recently used categorisation.
    """
    folder = _expenses_dir()
    md_files = sorted(folder.glob("*.md"), key=lambda p: p.name, reverse=True)

    seen: dict[str, str] = {}
    for md_file in md_files:
        try:
            content = md_file.read_text(encoding="utf-8")
            for tx in _parse_markdown_table(content):
                name = tx.get("name", "").strip()
                category = tx.get("category", "").strip()
                if name and category and name not in seen:
                    seen[name] = category
        except Exception:
            continue

    return [{"name": name, "category": category} for name, category in seen.items()]


def generate_expenses_summary() -> Path:
    """Read all monthly notes and write a static Expenses Summary.md to the vault.

    Mirrors the three sections of the DataviewJS dashboard:
      1. Category totals by month (Personal / Shared)
      2. 3-month rolling average (Personal / Shared)
      3. Top merchant per category — last 3 months (Personal / Shared)
    """
    folder = _expenses_dir()
    md_files = sorted(folder.glob("*.md"), key=lambda p: p.name)

    month_totals: dict[str, dict[str, dict[str, float]]] = {}
    all_txs: list[dict] = []

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        period = md_file.name[:7]  # YYYY-MM

        account = "Personal"
        fm = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if fm:
            for line in fm.group(1).splitlines():
                if line.startswith("account:"):
                    account = line.split(":", 1)[1].strip()
                    break

        if period not in month_totals:
            month_totals[period] = {
                a: {c: 0.0 for c in VALID_CATEGORIES} for a in ["Personal", "Shared"]
            }

        for tx in _parse_markdown_table(content):
            amount = tx.get("amount")
            cat = tx.get("category", "")
            if amount is None or cat not in VALID_CATEGORIES:
                continue
            month_totals[period][account][cat] = round(
                month_totals[period][account][cat] + amount, 2
            )
            all_txs.append({"period": period, "account": account,
                             "name": tx.get("name", ""), "amount": amount, "category": cat})

    sorted_months = sorted(month_totals.keys(), reverse=True)
    n = len(sorted_months)
    oldest = sorted_months[-1] if sorted_months else "—"
    newest = sorted_months[0] if sorted_months else "—"

    grand_total = round(sum(
        month_totals[m][a][c]
        for m in sorted_months for a in ["Personal", "Shared"] for c in VALID_CATEGORIES
    ), 2)
    personal_total = round(sum(
        month_totals[m]["Personal"][c] for m in sorted_months for c in VALID_CATEGORIES
    ), 2)
    shared_total = round(sum(
        month_totals[m]["Shared"][c] for m in sorted_months for c in VALID_CATEGORIES
    ), 2)

    range_label = oldest if oldest == newest else f"{oldest} → {newest}"

    def _row(cells: list) -> str:
        return "| " + " | ".join(str(c) for c in cells) + " |"

    def _sep(n_cols: int) -> str:
        return "| " + " | ".join("---" for _ in range(n_cols)) + " |"

    def _fmt(v: float) -> str:
        return f"€{v:.2f}" if v > 0 else "—"

    lines: list[str] = []
    lines += [
        "# 💸 Expenses Summary",
        "",
        f"> Generated {date.today().isoformat()}. Run `/generate-summary` to refresh.",
        "",
        f"**Total: €{grand_total:.2f}** · {range_label} · {n} month{'s' if n != 1 else ''}",
        f"Personal: €{personal_total:.2f} · Shared: €{shared_total:.2f}",
        "",
        "---",
        "",
        "## 🗓 Category totals by month",
        "",
    ]

    col_headers = ["Month"] + VALID_CATEGORIES + ["**Total**"]
    for account in ["Personal", "Shared"]:
        lines.append(f"### {account}")
        lines.append(_row(col_headers))
        lines.append(_sep(len(col_headers)))
        for m in sorted_months:
            vals = [month_totals[m][account][c] for c in VALID_CATEGORIES]
            total = round(sum(vals), 2)
            lines.append(_row([m] + [_fmt(v) for v in vals] + [f"**€{total:.2f}**"]))
        lines.append("")

    lines += ["---", "", "## 📈 3-month rolling average", ""]

    avg_headers = ["Period"] + VALID_CATEGORIES + ["**Avg total**"]
    for account in ["Personal", "Shared"]:
        lines.append(f"### {account}")
        lines.append(_row(avg_headers))
        lines.append(_sep(len(avg_headers)))
        if n < 3:
            avgs = [round(sum(month_totals[m][account][c] for m in sorted_months) / n, 2)
                    for c in VALID_CATEGORIES]
            total_avg = round(sum(avgs), 2)
            period_label = f"{oldest}–{newest} ({n}mo)"
            lines.append(_row([period_label] + [_fmt(v) for v in avgs] + [f"**€{total_avg:.2f}**"]))
        else:
            for i in range(n - 2):
                win = sorted_months[i:i + 3]
                avgs = [round(sum(month_totals[m][account][c] for m in win) / 3, 2)
                        for c in VALID_CATEGORIES]
                total_avg = round(sum(avgs), 2)
                lines.append(_row([f"{win[2]}–{win[0]}"] + [_fmt(v) for v in avgs] + [f"**€{total_avg:.2f}**"]))
        lines.append("")

    lines += ["---", "", "## 🏅 Top merchant per category", ""]

    window3 = set(sorted_months[:3])
    window3_label = f"{sorted_months[min(2, n - 1)]}–{sorted_months[0]}" if n > 1 else sorted_months[0]
    lines.append(f"*Highest-spend merchant per category · {window3_label}*")
    lines.append("")

    def _clean_merchant(raw: str) -> str:
        s = re.sub(r"^COMPRA\s+\d+\s+", "", raw, flags=re.IGNORECASE)
        s = re.sub(r"^LEV ATM\s+\d+\s+", "ATM ", s, flags=re.IGNORECASE)
        s = re.sub(r"^PAGSERV\s+", "", s, flags=re.IGNORECASE)
        s = re.sub(r"^DD\s+", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s+CONTACTLESS\s*$", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s{2,}", " ", s)
        s = re.sub(r"\s+[\d/]{6,}\s*.*$", "", s)
        return s.strip()

    top_headers = ["Category", "Merchant", "3mo total", "Txns"]
    for account in ["Personal", "Shared"]:
        merchant_map: dict[str, dict[str, list]] = {}
        for tx in all_txs:
            if tx["period"] not in window3 or tx["account"] != account:
                continue
            merchant = _clean_merchant(tx["name"])
            cat = tx["category"]
            merchant_map.setdefault(cat, {}).setdefault(merchant, []).append(tx["amount"])

        lines.append(f"### {account}")
        lines.append(_row(top_headers))
        lines.append(_sep(len(top_headers)))
        for cat in VALID_CATEGORIES:
            if cat not in merchant_map:
                continue
            top = max(
                ({"name": name, "total": round(sum(amts), 2), "txns": len(amts)}
                 for name, amts in merchant_map[cat].items()),
                key=lambda m: m["total"],
            )
            lines.append(_row([cat, top["name"], f"€{top['total']:.2f}", top["txns"]]))
        lines.append("")

    output_path = OBSIDIAN_VAULT_PATH / "02-Personal/Areas/PFM/Expenses Summary.md"
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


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
    raw = raw.strip().lower().replace("-", "_").replace("/", "_")

    m = re.fullmatch(r'(\d{1,2})_(\d{2}(?:\d{2})?)', raw)
    if m:
        mm = m.group(1).zfill(2)
        yy = m.group(2)[-2:]
        return f"{mm}_{yy}"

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

    instrument_filter = (args.instrument or "").lower().replace(" ", "_")
    account_filter = (args.account or "").lower()

    results = []
    for inst in INSTRUMENT_FOLDERS:
        if instrument_filter and inst != instrument_filter:
            continue
        for acct in ACCOUNT_FOLDERS:
            if account_filter and acct != account_filter:
                continue
            for stem in [period, f"{period}_cr"]:
                exts = [".xlsx", ".pdf"] if stem == period else [".xlsx"]
                for ext in exts:
                    candidate = BASE_DIR / "monthly_spend" / inst / acct / f"{stem}{ext}"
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

    suffix = path.suffix.lower()
    if suffix not in (".xlsx", ".pdf"):
        print(f"❌ Expected .xlsx or .pdf file, got: {path.suffix}", file=sys.stderr)
        sys.exit(1)

    instrument, account = derive_instrument_account(str(path))

    if suffix == ".pdf":
        transactions = parse_pdf(str(path), instrument=instrument)
    else:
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
    """Fetch merchant→category history from Obsidian and output JSON."""
    merchants = fetch_merchant_categories()

    output = {
        "merchant_count": len(merchants),
        "merchants": merchants,
    }

    print(json.dumps(output, indent=2, ensure_ascii=False))


# ─── Subcommand: write ───────────────────────────────────────────────────────

def cmd_write(args):
    """Read a classified-transactions JSON and write to monthly notes in the Obsidian vault.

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

    for tx in transactions:
        cat = tx.get("category", "")
        if cat not in VALID_CATEGORIES:
            print(f"⚠ Unknown category '{cat}' for '{tx['name']}', setting to 'Other'.",
                  file=sys.stderr)
            tx["category"] = "Other"
            tx["notes"] = tx.get("notes", "") or "Auto-classified as Other — please review"

    # Group by year-month so each month gets one note
    by_month: dict[str, list[dict]] = {}
    for tx in transactions:
        year_month = tx["date"][:7]  # "YYYY-MM"
        by_month.setdefault(year_month, []).append(tx)

    total_written = 0
    total_duplicates = 0
    total_flagged = sum(1 for tx in transactions if not tx.get("category") or tx["category"] == "Other")

    for year_month, month_txs in sorted(by_month.items()):
        print(f"\n📝 {year_month} — {instrument} / {account} ({len(month_txs)} transactions)",
              file=sys.stderr)
        written, dupes = write_monthly_note(year_month, instrument, account, month_txs)
        total_written += written
        total_duplicates += dupes
        print(f"   Written: {written}  Duplicates: {dupes}", file=sys.stderr)

    summary = {
        "written": total_written,
        "duplicates": total_duplicates,
        "flagged_other": total_flagged,
        "total": len(transactions),
    }

    print(f"\n{'=' * 60}", file=sys.stderr)
    print(f"✅ Done!", file=sys.stderr)
    print(f"   Written:    {total_written}", file=sys.stderr)
    print(f"   Duplicates: {total_duplicates}", file=sys.stderr)
    print(f"   Flagged:    {total_flagged} (classified as Other)", file=sys.stderr)
    print(f"{'=' * 60}\n", file=sys.stderr)

    print(json.dumps(summary, indent=2))

    json_path.unlink()


# ─── Subcommand: generate-summary ───────────────────────────────────────────

def cmd_generate_summary(args):
    """Write a static Expenses Summary.md to the vault."""
    output_path = generate_expenses_summary()
    print(f"✅ Summary written to {output_path}", file=sys.stderr)


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Monthly Expense Importer — parse, classify (via agent), write to Obsidian"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_scan = subparsers.add_parser(
        "scan",
        help="Discover Excel files for a period (e.g. '03_26', 'Mar 2026')",
    )
    p_scan.add_argument("period", help="Period string, e.g. '03_26', 'Mar 2026', 'march 26'")
    p_scan.add_argument("--instrument", help="Filter: bank or credit_card", default="")
    p_scan.add_argument("--account", help="Filter: personal or shared", default="")
    p_scan.set_defaults(func=cmd_scan)

    p_parse = subparsers.add_parser(
        "parse",
        help="Parse an Excel file and output transactions as JSON",
    )
    p_parse.add_argument("file_path", help="Path to the .xlsx file")
    p_parse.set_defaults(func=cmd_parse)

    p_fetch = subparsers.add_parser(
        "fetch-context",
        help="Fetch recent Obsidian transactions for classification context",
    )
    p_fetch.set_defaults(func=cmd_fetch_context)

    p_write = subparsers.add_parser(
        "write",
        help="Write classified transactions to the Obsidian vault from a JSON file",
    )
    p_write.add_argument(
        "classified_json",
        help="Path to the JSON file with classified transactions",
    )
    p_write.set_defaults(func=cmd_write)

    p_summary = subparsers.add_parser(
        "generate-summary",
        help="Write a static Expenses Summary.md to the vault",
    )
    p_summary.set_defaults(func=cmd_generate_summary)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
