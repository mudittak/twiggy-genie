# Twiggy Genie

Food ordering from any AI assistant over MCP (food app "Twiggy", 6 cities).

**Status:** work in progress. Built so far: database, dataset seed, users, signup, login, profile, test tokens, and the commerce API (search, menu, cart, preview, place, track, cancel) and the MCP server.

## Live API

https://twiggy-genie-dln5.onrender.com (interactive docs at `/docs`)

It runs on a free server that sleeps when idle, so the first request can be slow.

## Connect over MCP

Endpoint: `https://twiggy-genie-dln5.onrender.com/mcp` (Streamable HTTP), header `Authorization: Bearer <token>`.
Get a token as shown below.

MCP Inspector (needs Node.js):

```powershell
npx -y @modelcontextprotocol/inspector --cli https://twiggy-genie-dln5.onrender.com/mcp --transport http --header "Authorization: Bearer <token>" --method tools/list
```

Cursor (`~/.cursor/mcp.json`):

```json
{"mcpServers": {"twiggy": {"url": "https://twiggy-genie-dln5.onrender.com/mcp",
  "headers": {"Authorization": "Bearer <token>"}}}}
```

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`,
`track_order`, `cancel_order`, plus `update_cart_item` and `clear_cart`.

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
