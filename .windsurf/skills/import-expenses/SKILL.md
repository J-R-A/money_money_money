---
name: import-expenses
description: Import monthly bank/credit card expenses from an Excel file into a Notion database. Parses Activobank Excel exports, classifies each transaction into a spending category, and writes results to Notion with duplicate prevention. Use this when the user wants to import expenses, process bank statements, or classify transactions.
---

# Import Monthly Expenses

This skill imports transactions from an Activobank Excel export (`.xlsx`), classifies each one, and writes them to a Notion database.

## Prerequisites

- Python 3.11+ with dependencies installed (`pip install -r requirements.txt`)
- A `.env` file at the project root with `NOTION_API_TOKEN` and `NOTION_DATABASE_ID` (see `.env.example`)
- The Notion database must have: **Name** (title), **Date** (date), **Amount** (number), **Category** (select), **Account** (select), **Instrument** (select), **Notes** (rich text)

## Execution Steps

### Step 1 — Discover files

The user may describe the period informally (e.g. `"Feb 2026"`, `"03_26"`, `"March 26"`) and optionally specify which accounts (e.g. `"bank only"`, `"personal"`, `"all"`). Translate their request into a `scan` call:

```bash
python expense_importer.py scan "<period>" [--instrument bank|credit_card] [--account personal|shared]
```

Examples:
- *"import all accounts for March 2026"* → `python expense_importer.py scan "Mar 2026"`
- *"import bank only for 03_26"* → `python expense_importer.py scan "03_26" --instrument bank`
- *"import personal credit card Feb 2026"* → `python expense_importer.py scan "Feb 2026" --instrument credit_card --account personal`

The command outputs JSON listing all matching files with their `instrument` and `account`. If no files are found for the given period, tell the user and stop.

### Step 2 — Parse each discovered file

For each file returned by `scan`, run:

```bash
python expense_importer.py parse <file>
```

This outputs JSON with `instrument`, `account`, `transaction_count`, and `transactions` (each with `date`, `name`, `amount`). Collect all transactions from all files, keeping `instrument` and `account` per transaction.

### Step 3 — Fetch Notion context

```bash
python expense_importer.py fetch-context
```

This outputs JSON with the most recent 200 Notion transactions (each with `name`, `date`, `amount`, `category`). Use these for matching in Step 4.

### Step 4 — Classify each transaction

For every transaction collected in Step 2:

**a) Check for an existing match:** Look through the Notion context from Step 3 for a transaction with a very similar `name`. If a strong match exists, reuse its `category`.

**b) Before classifying**, check the **Custom Rules** in [`categories.md`](./categories.md). Some transactions must be **skipped entirely** (internal transfers), and known merchants have pre-assigned categories.

**c) If no rule or match applies**, classify using the category definitions in [`categories.md`](./categories.md).

**d) Set `notes` according to the Notes Rules in [`categories.md`](./categories.md).**

### Step 5 — Create classified JSON files

Since multiple files may have been parsed, create **one `classified_transactions.json` per source file** (e.g. `classified_bank_personal.json`, `classified_bank_shared.json`), each with:

```json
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
    }
  ]
}
```

### Step 6 — Write each file to Notion

For each classified JSON file:

```bash
python expense_importer.py write <classified_file.json>
```

This checks for duplicates automatically and writes new transactions.

### Step 7 — Report

Tell the user a combined summary across all files:
- How many transactions were **written** (total)
- How many were **skipped** (duplicates)
- How many were **flagged** as "Other" (need manual review), broken down by file if helpful

If any were flagged as "Other", remind the user to review and correct them in Notion — corrections feed back into future classifications via Step 4a.
