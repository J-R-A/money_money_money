Generate a static Expenses Summary.md in the Obsidian vault.

Run:

```bash
source money_env/bin/activate && python expense_importer.py generate-summary
```

This reads all monthly expense notes and writes `02-Personal/Areas/PFM/Expenses Summary.md` with:
- Category totals by month (Personal and Shared)
- 3-month rolling average (Personal and Shared)
- Top merchant per category for the last 3 months (Personal and Shared)

The file is plain markdown — no DataviewJS — so it can be read by any tool with vault access. It mirrors the live dashboard exactly. Run it any time you want a fresh snapshot, or after any `/import-expenses` run.
