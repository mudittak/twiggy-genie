# Learning notes

## 1A: database and tables
- One SQLAlchemy class = one table. A foreign key makes every dish belong to a real restaurant.
- CHECK constraints reject bad values inside the database, whatever code writes to it.
- Without `relationship()`, the ORM does not know to insert the restaurant first. Flush the parent first.

## 1B: seed script
- Validate every row (Pydantic, strict) before writing anything.
- One transaction: all rows are saved, or none.
- Upsert (`ON CONFLICT DO UPDATE`): re-running updates by id instead of duplicating or deleting.
- Allergens are a closed list, so a misspelling fails loudly.

## Things that went wrong
- The dataset README says spice_level is 1-5, but 430 dishes use 0. The code allows 0-5.
- A Windows `DATABASE_URL` from another project silently overrode `.env`. Fix: `load_dotenv(override=True)`.
- The local DNS could not resolve the Neon host, while 8.8.8.8 could.

## 2A: users, signup, login
- Passwords are stored as Argon2id hashes (slow and salted), never as text.
- API tokens are random strings; only their SHA-256 is stored. They expire after 30 days and can be revoked by deleting the row.
- diet, allergens and city are required at signup: a silent default could break a safety rule.
- Routes are thin; rules live in `services/`, so REST and MCP can share them.
- Not done yet: rate limiting on login and signup.

## 2B: profile and eval token
- `current_user` is one dependency used by every private route, so no route can skip the check.
- No user id in `/api/me`: a user cannot even ask for someone else's profile.
- Without lat/lng, the delivery point is the average of that city's restaurants. It is computed on read.
- PUT replaces the whole profile: an omitted optional field is cleared.

## 3A: search and menu
- `services/safety.py` is the single diet and allergen rule; search and menu call it, cart and order will too.
- Search returns only open restaurants in the user's city with at least one dish that is safe and passes every filter.
- ETA = prep minutes + straight-line distance at an assumed 20 km/h. Real roads are longer.
- Restaurant descriptions are never returned, so injected text cannot reach a language model through these calls.
- The menu lists unsafe dishes with the reason; search hides them.
- Only `is_open` is enforced, not `open_hours`.

## 3B: cart
- A cart is just the user's rows in `cart_items`; no separate carts table is needed.
- Every add checks: dish exists, restaurant open and in the user's city, diet and allergens, one restaurant per cart.
- The user row is locked during a change so two requests cannot both pass the one-restaurant check (Postgres only; not covered by tests).
- `view` re-checks everything, because the profile or restaurant may have changed since the add.
- Over budget is a flag, not a block.

## 3C: preview, place, track, cancel
- The confirmation id is random and stored in the database with the user, a fingerprint of the cart and address, and a 10 minute expiry. It works once. Code enforces this, so no prompt or injected text can skip the preview.
- A new preview removes the older unused ids.
- place re-checks diet, allergens and restaurant status.
- Above Rs 2000, place also needs `confirm_large`. Limit: code cannot prove a human said yes; the caller sends that flag. The Genie app must block this itself.
- Status is computed from the clock (SIM_SPEED speeds it up). Cancel is allowed only while PLACED or ACCEPTED.

## 4: MCP server
- MCP is a standard way for AI apps to discover and call tools. Ours is Streamable HTTP at `/mcp`, inside the same FastAPI app.
- Tools are thin wrappers over `services/`, so every rule from REST applies.
- Type hints and Pydantic models become each tool's input and output schema.
- A request without a valid bearer token gets HTTP 401. Each tool looks the user up from the token; no tool takes a user id.
- Rule errors come back as tool errors with the reason, so the model can react.
- Stateless: no MCP session is kept on the server.
- Host/Origin checking is off: the server is public and protected by the bearer token.
