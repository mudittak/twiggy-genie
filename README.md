# Twiggy Genie

Food ordering from any AI assistant over MCP (food app "Twiggy", 6 cities).

**Status:** work in progress. Built so far: database, dataset seed, signup and login.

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

## Planned pieces

- **Commerce API:** restaurants, menus, carts, orders, order-status simulator.
- **MCP server:** remote (Streamable HTTP) at `/mcp`, bearer token per user.
- **Genie web app:** streaming chat, visible tool calls, live cart panel.
