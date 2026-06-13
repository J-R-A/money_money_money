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

# Fetch deduplicated merchant→category history from all Obsidian notes
python expense_importer.py fetch-context

# Write a classified JSON file to Obsidian (deletes the JSON on success)
python expense_importer.py write "classified_bank_personal.json"
```

## Data Layout

```
monthly_spend/                                    # input: Activobank exports (gitignored)
  bank/
    personal/   *.xlsx
    shared/     *.xlsx  (also *_cr.xlsx for Pluxee meal card — merged into the same note)
  credit_card/
    personal/   *.xlsx
    shared/     *.xlsx

viajante_vault/02-Personal/Areas/PFM/
  Expenses/                                       # output: monthly transaction notes
    2026-03_Account_Personal.md
    2026-03_Credit_Card_Shared.md
    ...
  Expenses Dashboard.md                           # DataviewJS dashboard (totals by account, 3-month rolling avg, top merchants)
```

Each output note has YAML frontmatter (`period`, `instrument`, `account`) and a markdown table with one row per transaction (`date`, `name`, `amount`, `category`, `notes`). Re-running the same import appends only new rows; duplicates are skipped.

## Slash Commands

| Command | What it does |
|---|---|
| `/import-expenses <period> [filters]` | Full import workflow: discover → parse → classify → write → regenerate summary → report |
| `/generate-summary` | Regenerate the static `Expenses Summary.md` from all monthly notes |
| `/validate-expenses` | Scan all expense notes for invalid categories, suggest and apply fixes |
| `/snapshot-portfolio` | Create a dated snapshot from Portfolio Tracker values |
| `/snapshot-portfolio luisa` | Create a dated snapshot from Fundo Luísa values |
| `/add-instrument <name>` | Add a new instrument to the Portfolio Tracker |
| `/add-instrument luisa <name>` | Add a new instrument to Fundo Luísa |
| `/remove-instrument <name>` | Archive or remove an instrument from the Portfolio Tracker |
| `/remove-instrument luisa <name>` | Archive or remove an instrument from Fundo Luísa |

Classification rules for `/import-expenses` live in `.claude/commands/import-expenses-categories.md`.

`/import-expenses` examples:
```
/import-expenses all accounts for March 2026
/import-expenses bank only for 03_26
/import-expenses personal credit card Feb 2026
```

## Architecture

`expense_importer.py` is a single-file CLI with four subcommands that form a pipeline:

1. **scan** → finds `.xlsx` files for a period
2. **parse** → reads an `.xlsx` and returns normalized transactions (ISO dates, sign-normalized amounts)
3. **fetch-context** → reads all Obsidian notes and returns a deduplicated merchant→category map for the classifier
4. **write** → takes a `classified_transactions.json`, groups by month, deduplicates, and writes/appends monthly notes

The classification step is intentionally external — performed by an AI agent reading `.claude/commands/import-expenses-categories.md`.

### Key Behaviors

- **Sign convention:** bank statements use negative = expense; credit card uses positive = expense. Pluxee meal card also uses negative = expense. All normalized to positive amounts on output.
- **Pluxee meal card format (`*_cr.xlsx`):** detected by the presence of an `Estabelecimento` column. Merchant name is already clean. Top-ups (positive amounts) are filtered by the standard bank sign convention. These files live in `bank/shared/` and are written to the same monthly note as the regular bank/shared statement.
- **Duplicate detection:** exact match on date + amount + name, checked against existing rows in the target monthly note.
- **Skipped rows:** credit card payment rows (matched by Portuguese-language patterns) are filtered during `parse`. Internal transfers (e.g. `TRF P/ Conta Casa`) are excluded by the agent via Custom Rules in `import-expenses-categories.md` and never appear in the classified JSON.
- **Category fallback:** unrecognized categories are auto-corrected to `"Other"` with a note.
- **Multi-month batches:** if a statement spans month boundaries, transactions are grouped and written into separate monthly notes.
- **Date ordering:** rows within each monthly note are always sorted by date, including when new transactions are appended from a second source (e.g. meal card).

### Valid Categories

`Housing`, `Utilities`, `Subscriptions — Productivity`, `Subscriptions — Entertainment`, `Groceries`, `Transport`, `Childcare`, `Eating out`, `Health & Care`, `Shopping`, `Leisure & hobbies`, `Education`, `Other`

## Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `OBSIDIAN_VAULT_PATH` | Path to the Obsidian vault | `~/repos/viajante_vault` |
| `OBSIDIAN_EXPENSES_FOLDER` | Subfolder inside the vault for expense notes | `02-Personal/Areas/PFM/Expenses` |
