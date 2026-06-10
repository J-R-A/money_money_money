Scan all Obsidian expense notes for invalid categories and interactively fix them.

---

## Step 1 — Read the valid category list

Load `.claude/commands/import-expenses-categories.md` to get the valid categories.

## Step 2 — Scan all expense notes

Read every `.md` file in `$OBSIDIAN_VAULT_PATH/02-Personal/Areas/PFM/Expenses/` (default vault: `~/repos/viajante_vault`). For each file, parse the markdown table and collect every row where the `category` value is not in the valid list.

For each mismatch collect:
- file path
- the full row (date, name, amount, category, notes)
- the invalid category value

## Step 3 — Report and suggest fixes

If no mismatches are found, tell the user everything is clean and stop.

If mismatches are found, show them all at once in a table:

| # | File | Date | Name | Bad category | Suggested fix |
|---|---|---|---|---|---|

For each mismatch, suggest the most likely correct category by looking at the merchant name — same logic as during import (use the category definitions in `import-expenses-categories.md`).

## Step 4 — Confirm fixes with the user

Ask the user to confirm each suggested fix. They can:
- Accept all suggestions at once
- Accept individual ones
- Override a suggestion with a different category

## Step 5 — Apply fixes

For each confirmed fix, edit the file directly: replace the bad category value in that table row with the correct one. Be careful to only change the `category` cell and leave the rest of the row intact.

After all edits, report how many rows were fixed.
