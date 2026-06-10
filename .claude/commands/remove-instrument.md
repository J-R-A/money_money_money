Archive (or hard-delete) an investment instrument from a portfolio tracking note.

The instrument to remove is: $ARGUMENTS

If the argument includes `luisa` (e.g. `/remove-instrument luisa VWCE`), target the Fundo Luísa tracker. Otherwise, target the main Portfolio Tracker.

---

## If argument includes `luisa` — Fundo Luísa

Hard delete is only appropriate if the instrument was added by mistake and has no snapshot history. Ask the user which they want if it's not clear.

### Steps — Archive (default)

**1 — Identify the instrument**

Read the frontmatter of `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Fundo Luísa.md` and find the matching `<key>_value` entry. Show the matching key and ask for confirmation before making any changes.

**2 — Edit Fundo Luísa.md**

- Frontmatter: set `<key>_value: 0`
- DataviewJS summary block: strike through the instrument name in the table row (e.g. `~~VWCE~~`) and keep the row with a `—` value so the archive is visible

**3 — Report**

Tell the user the instrument is archived: zeroed out in frontmatter, struck through in the summary.

### Steps — Hard delete

**1 — Edit Fundo Luísa.md**

- Frontmatter: remove the `<key>_value` key (and `<key>_units` / `<key>_price` if present)
- DataviewJS summary block: remove the row for this instrument

**2 — Edit _Snapshot Template.md**

File: `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Fundo Luísa/Snapshots/_Snapshot Template.md`

Remove the `<key>: 0` field.

**3 — Report**

Tell the user the instrument was deleted. Existing snapshot files still contain the field — harmless, but can be cleaned up manually.

---

## Default — Portfolio Tracker

Hard delete is only appropriate if the instrument was added by mistake and has no real snapshot history. Ask the user which they want if it's not clear from context.

### Steps — Archive (default)

**1 — Identify the instrument**

Read the instruments array in `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Portfolio Tracker.md` and find the entry whose `name` or `key` matches the argument. Show the matching line and ask for confirmation before making any changes.

**2 — Edit Portfolio Tracker.md**

- Instruments array: set `archived: true` and `contributes: false` on the matching line. Leave everything else unchanged.
- Frontmatter: set `<key>_value: 0`. Leave the min/target/max keys in place.

**3 — Report**

Tell the user:
- The instrument is archived: gone from current view, preserved in history with a strikethrough column header
- The frontmatter value was zeroed out
- min/target/max keys were left in place — they can delete them manually if they want a clean frontmatter

### Steps — Hard delete

**1 — Edit Portfolio Tracker.md**

- Frontmatter: remove all four keys: `<key>_value`, `<key>_min`, `<key>_target`, `<key>_max`
- Instruments array: remove the line entirely

**2 — Edit _Snapshot Template.md**

File: `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Portfolio Snapshots/_Snapshot Template.md`

Remove the `<key>: 0` field.

**3 — Report**

Tell the user:
- The instrument was fully deleted
- Existing snapshot files still contain the field in their frontmatter — harmless, but they can clean it up manually if desired
- The history column for this instrument is now gone
