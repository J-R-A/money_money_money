Import monthly bank/credit card expenses from Activobank Excel exports into the Obsidian vault. Classifies each transaction and writes results with duplicate prevention.

The user's request is: $ARGUMENTS

---

## Step 1 — Discover files

Parse the user's request to extract the period and any optional filters (instrument, account). Accept informal formats like `"Feb 2026"`, `"03_26"`, `"March 26"`.

```bash
source money_env/bin/activate && python expense_importer.py scan "<period>" [--instrument bank|credit_card] [--account personal|shared]
```

Examples:
- *"import all accounts for March 2026"* → `scan "Mar 2026"`
- *"import bank only for 03_26"* → `scan "03_26" --instrument bank`
- *"import personal credit card Feb 2026"* → `scan "Feb 2026" --instrument credit_card --account personal`

If no files are found, tell the user and stop.

## Step 2 — Parse each file

For each file in the scan output:

```bash
source money_env/bin/activate && python expense_importer.py parse <file>
```

Collect all transactions, keeping `instrument` and `account` per transaction.

## Step 3 — Fetch Obsidian context

```bash
source money_env/bin/activate && python expense_importer.py fetch-context
```

Returns a deduplicated list of `{name, category}` pairs — one entry per unique merchant, using the most recent categorisation. Use this for name-matching in Step 4.

## Step 4 — Classify each transaction

Read the classification rules from `.claude/commands/import-expenses-categories.md` before starting.

For each transaction:

**a) Custom Rules first** — check categories.md Custom Rules. Transactions matching the "skip entirely" list must be excluded from the output JSON completely (do not write them to Obsidian).

**b) Obsidian context match** — if a transaction in the context has a very similar `name`, reuse its `category`.

**c) Category definitions** — if no match, classify using the category table in categories.md.

**d) Set `notes`** — follow the Notes Rules in categories.md exactly.

## Step 5 — Create classified JSON files

One file per source file. Name each JSON after the source file's stem to avoid collisions (e.g. `02_26.xlsx` → `classified_02_26_account_shared.json`; `02_26_cr.xlsx` → `classified_02_26_cr_account_shared.json`):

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

## Step 6 — Write to Obsidian

For each classified JSON file:

```bash
source money_env/bin/activate && python expense_importer.py write <classified_file.json>
```

## Step 7 — Regenerate summary

```bash
source money_env/bin/activate && python expense_importer.py generate-summary
```

This writes a static `Expenses Summary.md` to the vault with the same aggregations as the dashboard (monthly totals, rolling averages, top merchants). Always run this after writing so the summary stays in sync.

## Step 8 — Report

Give the user a combined summary:
- Transactions **written**
- Transactions **skipped** (duplicates)
- Transactions **flagged** as "Other" (need manual review in Obsidian)

If any were flagged as "Other", remind the user that correcting them in Obsidian feeds back into future auto-classification.
