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

### Step 1 — Parse the Excel file

The user provides a file path to an `.xlsx` file under `monthly_spend/`. Run:

```bash
python expense_importer.py parse <file_path>
```

This outputs JSON to stdout with `file`, `instrument`, `account`, `transaction_count`, and `transactions` (each with `date`, `name`, `amount`). Save the `instrument` and `account` values for later.

### Step 2 — Fetch Notion context

```bash
python expense_importer.py fetch-context
```

This outputs JSON with the most recent 200 Notion transactions (each with `name`, `date`, `amount`, `category`). Use these for matching in Step 3.

### Step 3 — Classify each transaction

For every transaction from Step 1:

**a) Check for an existing match:** Look through the Notion context from Step 2 for a transaction with a very similar `name`. If a strong match exists, reuse its `category`.

**b) If no match, classify it yourself** using the categories below. The context is a **Portuguese household**, descriptions are in **Portuguese**, currency is **EUR**.

| Category | Description |
|---|---|
| Housing | Rent, mortgage, condo fees, home insurance, property tax |
| Utilities | Electricity, water, gas, internet, phone bill |
| Subscriptions — Productivity | SaaS tools, cloud storage, AI tools, work-related software |
| Subscriptions — Entertainment | Streaming services, music, gaming, news |
| Groceries | Supermarkets, food shops, fresh markets |
| Transport | Fuel, public transport, tolls, parking, car insurance, car maintenance |
| Childcare | Nursery, babysitter, school fees, children's activities |
| Eating out | Restaurants, cafes, takeaway, delivery apps |
| Health | Pharmacy, doctor visits, dentist, health insurance, optician |
| Shopping | Clothing, footwear, decoration, furniture, household items, appliances |
| Leisure & hobbies | Sports, cultural events, hobbies, books, toys, travel |
| Education | Courses, online learning, textbooks, workshops |
| Other | Anything that doesn't clearly fit the above |

**c) If uncertain**, assign `Other` and set `notes` to `"Auto-classified as Other — please review"`. Otherwise `notes` is `""`.

### Step 4 — Create classified JSON

Write a file `classified_transactions.json` with this structure:

```json
{
  "instrument": "<from step 1>",
  "account": "<from step 1>",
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

Every transaction from Step 1 must appear with `category` and `notes` added.

### Step 5 — Write to Notion

```bash
python expense_importer.py write classified_transactions.json
```

This checks for duplicates automatically and writes new transactions.

### Step 6 — Report

Tell the user:
- How many transactions were **written**
- How many were **skipped** (duplicates)
- How many were **flagged** as "Other" (need manual review)

If any were flagged as "Other", remind the user to review and correct them in Notion — corrections feed back into future classifications via Step 3a.
