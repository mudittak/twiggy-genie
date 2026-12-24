# Twiggy Genie

Food ordering from any AI assistant over MCP (food app "Twiggy", 6 cities).

**Status:** work in progress. Built so far: database, dataset seed, users, signup, login, profile, test tokens, and the commerce API (search, menu, cart, preview, place, track, cancel).

## Live API

https://twiggy-genie-dln5.onrender.com (interactive docs at `/docs`)

It runs on a free server that sleeps when idle, so the first request can be slow.

## Run locally

1. Copy `.env.example` to `.env` and set `DATABASE_URL`.
2. Put the dataset zip in the repo root.
3. In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
cd backend
..\.venv\Scripts\python -m app.seed
..\.venv\Scripts\python -m uvicorn app.main:app --reload
```

API docs: http://127.0.0.1:8000/docs

## Get a test token

No signup needed. Each call creates a fresh user with the profile you send:

```powershell
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
Invoke-RestMethod -Method Post -Uri https://twiggy-genie-dln5.onrender.com/api/eval/token -ContentType 'application/json' -Body $body
```

Use it as `Authorization: Bearer <token>`. It lasts 30 days.

- `diet`: `veg`, `jain`, `eggetarian` or `nonveg`
- `allergens`: any of `dairy`, `gluten`, `soy`, `peanut`, `tree_nut`, `egg`, `shellfish` (or `[]`)
- `city`: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune
- `budget`: optional, in rupees

## Planned pieces

- **Commerce API:** restaurants, menus, carts, orders, order-status simulator.
- **MCP server:** remote (Streamable HTTP) at `/mcp`, bearer token per user.
- **Genie web app:** streaming chat, visible tool calls, live cart panel.
