# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

A personal finance tool that imports Portuguese bank/credit card transactions from Activobank `.xlsx` exports and writes them as markdown notes to an Obsidian vault. Classification is handled externally (by an AI agent); this script handles parsing, context fetching, and writing.

## Setup

```bash
python -m venv money_env
source money_env/bin/activate
pip install -r requirements.txt
cp .env.example .env   # set OBSIDIAN_VAULT_PATH if vault is not at ~/repos/viajante_vault
```

## CLI Commands

```bash
# Discover .xlsx files for a period (flexible formats: "Mar 2026", "03_26", "feb26", etc.)
python expense_importer.py scan "<period>" [--instrument bank|credit_card] [--account personal|shared]

# Parse an Excel file → JSON transactions (instrument/account derived from path)
python expense_importer.py parse "monthly_spend/bank/personal/03_26.xlsx"

# Fetch up to 200 recent Obsidian transactions for classification context
python expense_importer.py fetch-context

# Write a classified JSON file to Obsidian (deletes the JSON on success)
python expense_importer.py write "classified_bank_personal.json"
```

## Data Layout

```
monthly_spend/           # input: Activobank exports (gitignored)
  bank/
    personal/   *.xlsx
    shared/     *.xlsx
  credit_card/
    personal/   *.xlsx
    shared/     *.xlsx

~/repos/viajante_vault/Expenses/   # output: Obsidian notes
  2026-03_Account_Personal.md
  2026-03_Credit_Card_Shared.md
  ...
```

Each output note has YAML frontmatter (`period`, `instrument`, `account`) and a markdown table with one row per transaction (`date`, `name`, `amount`, `category`, `notes`). Re-running the same import appends only new rows; duplicates are skipped.

## Slash Command

`/import-expenses <period> [filters]` runs the full import workflow (discover → parse → classify → write → report). Examples:

```
/import-expenses all accounts for March 2026
/import-expenses bank only for 03_26
/import-expenses personal credit card Feb 2026
```

Classification rules live in `.windsurf/skills/import-expenses/categories.md`.

## Architecture

`expense_importer.py` is a single-file CLI with four subcommands that form a pipeline:

1. **scan** → finds `.xlsx` files for a period
2. **parse** → reads an `.xlsx` and returns normalized transactions (ISO dates, sign-normalized amounts)
3. **fetch-context** → reads existing Obsidian notes and returns recent transactions for the classifier
4. **write** → takes a `classified_transactions.json`, groups by month, deduplicates, and writes/appends monthly notes

The classification step is intentionally external — performed by an AI agent reading `.windsurf/skills/import-expenses/categories.md`.

### Key Behaviors

- **Sign convention:** bank statements use negative = expense; credit card uses positive = expense. Both are normalized to positive amounts on output.
- **Duplicate detection:** exact match on date + amount + name, checked against existing rows in the target monthly note.
- **Skipped rows:** internal transfers and credit card payment rows (matched by Portuguese-language patterns) are filtered during parse and never written.
- **Category fallback:** unrecognized categories are auto-corrected to `"Other"` with a note.
- **Multi-month batches:** if a statement spans month boundaries, transactions are grouped and written into separate monthly notes.

### Valid Categories

`Housing`, `Utilities`, `Subscriptions — Productivity`, `Subscriptions — Entertainment`, `Groceries`, `Transport`, `Childcare`, `Eating out`, `Health`, `Shopping`, `Leisure & hobbies`, `Education`, `Other`

## Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `OBSIDIAN_VAULT_PATH` | Path to the Obsidian vault | `~/repos/viajante_vault` |
| `OBSIDIAN_EXPENSES_FOLDER` | Subfolder inside the vault for expense notes | `Expenses` |
