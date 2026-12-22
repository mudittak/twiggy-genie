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
