Take a portfolio snapshot.

If the argument is `luisa`, snapshot the Fundo Luísa tracker. Otherwise, snapshot the main Portfolio Tracker.

Arguments: $ARGUMENTS

---

## If argument is `luisa` — Fundo Luísa snapshot

### Step 1 — Read Fundo Luísa.md

Read `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Fundo Luísa.md` and extract from its frontmatter:
- `vwce_units` and `vwce_price` → compute `vwce = round(vwce_units × vwce_price, 2)`
- `ca_value` → `ca`
- `conta_pais` → `conta_pais`
- Any additional `_value` keys — strip the `_value` suffix to get the snapshot key
- `last_updated` — use as the snapshot date

### Step 2 — Check for existing snapshot

Check if `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Fundo Luísa/Snapshots/<last_updated>.md` already exists. If it does, tell the user and ask whether to overwrite before proceeding.

### Step 3 — Compute total

Sum `vwce` + `ca` + `conta_pais` + any additional `_value` fields.

### Step 4 — Write the snapshot

Create `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Fundo Luísa/Snapshots/<last_updated>.md`:

```markdown
---
date: <last_updated>
vwce: <vwce>
ca: <ca_value>
conta_pais: <conta_pais>
<key>: <value>   ← one line per additional _value key, if any
total: <total>
---

**Notes:**
```

### Step 5 — Report

Tell the user the snapshot was created and which file it was written to.

---

## Default — Portfolio Tracker snapshot

### Step 1 — Read the Portfolio Tracker

Read `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Portfolio Tracker.md` and extract from its frontmatter:
- All keys ending in `_value` — these are the instrument values. Strip the `_value` suffix to get the snapshot key (e.g. `vwce_value` → `vwce`).
- `last_updated` — use this as the snapshot date.

Do not hardcode instrument names. Read whatever `_value` fields are present.

### Step 2 — Check for existing snapshot

Check if `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Portfolio Snapshots/<last_updated>.md` already exists. If it does, tell the user and ask whether to overwrite it before proceeding.

### Step 3 — Compute total

Sum all extracted `_value` fields to get the total.

### Step 4 — Write the snapshot

Create `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Portfolio Snapshots/<last_updated>.md` with the following structure:

```markdown
---
date: <last_updated>
<key>: <value>        ← one line per instrument, in the same order as the frontmatter
...
total: <total>
rebalance_triggered: false
---

**Market context:**

**Notes:**

**Next action:**
```

### Step 5 — Report

Tell the user the snapshot was created, which file it was written to, and remind them to open it to fill in the free-text sections (Market context, Notes, Next action) and set `rebalance_triggered: true` if they acted on a drift alert.
