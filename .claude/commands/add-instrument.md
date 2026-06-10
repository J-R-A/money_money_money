Add a new investment instrument to a portfolio tracking note in the Obsidian vault.

The instrument to add is: $ARGUMENTS

If the argument includes `luisa` (e.g. `/add-instrument luisa Savings Account`), target the Fundo Luísa tracker. Otherwise, target the main Portfolio Tracker.

---

## If argument includes `luisa` — Fundo Luísa

### 1 — Derive the key

Convert the instrument name to a lowercase underscore slug. Ask the user to confirm if it's ambiguous.

### 2 — Edit Fundo Luísa.md

File: `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Fundo Luísa.md`

**Frontmatter** — insert a new key before `last_updated`:
```yaml
<key>_value: 0
```

**DataviewJS summary block** — add a new row to the table inside the DataviewJS block, reading `curr.<key>_value`, and include it in the total computation.

### 3 — Edit _Snapshot Template.md

File: `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Fundo Luísa/Snapshots/_Snapshot Template.md`

Add a new field before `total:`:
```yaml
<key>: 0
```

### 4 — Report

Tell the user:
- What was added and where
- To update `<key>_value` with the real value
- That existing snapshot files won't have this field — they'll show "—" in history until new snapshots are created

---

## Default — Portfolio Tracker

### 1 — Derive the key

Convert the instrument name to a lowercase underscore slug (the `key` used in frontmatter and the instruments array). Examples:
- "Bonds ETF" → `bonds_etf`
- "Real Estate Fund" → `real_estate_fund`
- "iShares EM" → `ishares_em`

Ask the user to confirm the key if it's ambiguous.

### 2 — Edit Portfolio Tracker.md

File: `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Portfolio Tracker.md`

**a) Frontmatter** — insert four new keys before `last_updated`:
```yaml
<key>_value: 0
<key>_min: 0
<key>_target: 0
<key>_max: 0
```

**b) Instruments array** — insert a new line before the closing comment `// ────...`:
```js
  { name: "<Name>", key: "<key>", value: curr.<key>_value, min: curr.<key>_min, target: curr.<key>_target, max: curr.<key>_max, contributes: true, archived: false },
```

Set `contributes: true` and `archived: false` by default. If the user mentioned this instrument has no new contributions (like Crypto), set `contributes: false`.

### 3 — Edit _Snapshot Template.md

File: `/Users/JRAF/repos/viajante_vault/02-Personal/Areas/PFM/Portfolio Snapshots/_Snapshot Template.md`

Add a new field after the last instrument field (before `total:`):
```yaml
<key>: 0
```

### 4 — Report

Tell the user:
- What was added and where
- Which frontmatter keys to update with real values: `<key>_value`, `<key>_min`, `<key>_target`, `<key>_max`
- That existing snapshot files won't have this field, so they'll show "—" in the history table until new snapshots are created
