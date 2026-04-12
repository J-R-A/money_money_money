# Classification Rules

Context: **Portuguese household**, descriptions in **Portuguese**, currency **EUR**.

## Categories

| Category | Description |
|---|---|
| Housing | Rent, mortgage, condo fees, home insurance, property tax, cleaning services |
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

## Notes Rules

| Situation | `category` | `notes` |
|---|---|---|
| Confident in category | the category | `""` (empty) |
| Doesn't fit any category | `"Other"` | brief description of what it is (e.g. `"ATM withdrawal"`, `"Bank fee"`) |
| Uncertain what it is | `""` (empty) | `"Review"` |

## Custom Rules

These rules take priority over category matching and Notion context.

### Skip entirely — internal transfers

The following transactions are movements between personal accounts and must be **excluded from the classified JSON entirely** (do not write them to Notion):

- `TRF P/ Conta Casa` — transfer to shared house account
- `TRF P/ JOAO RUI ALVES ANDRADE AFONSO` — rent/internal transfer
- `TRF P/ Conta Pessoal` — transfer between own accounts

