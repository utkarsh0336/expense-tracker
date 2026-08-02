# Spec: Registration

## Overview
This step lets a visitor create a Spendly account. It builds directly on the
data layer from Step 1: submitting the existing `register.html` form must
validate the input, hash the password, and persist a new row in the `users`
table. Session creation and "already logged in" redirects are out of scope —
those belong to the upcoming Login and Logout step — so a successful
registration simply sends the user to `/login` to sign in with their new
credentials.

## Depends on
Step 1 (Database Setup) — requires `get_db()` and the `users` table
(`id`, `name`, `email`, `password_hash`, `created_at`) to already exist.

## Routes
- `GET /register` — renders the registration form — public (already exists, unchanged)
- `POST /register` — validates input, creates the account, redirects to `/login` on success or re-renders the form with an error on failure — public

## Database changes
No new tables, columns, or constraints. The existing `users` table already
has everything registration needs. Add two helper functions to
`database/db.py`:
- `get_user_by_email(email)` — `SELECT` by email, used for the pre-insert duplicate check
- `create_user(name, email, password)` — hashes the password with
  `werkzeug.security.generate_password_hash` and inserts the row via a
  parameterized `INSERT`

## Templates
- **Create:** none
- **Modify:** `templates/register.html` — repopulate the `name` and `email`
  inputs with the previously submitted values (`value="{{ name or '' }}"`,
  etc.) when the form is re-rendered after a validation error, so the user
  isn't forced to retype everything

## Files to change
- `app.py` — change `/register` to accept `GET` and `POST`; on `POST` run
  validation, call the new `database/db.py` helpers, and either redirect to
  `/login` or re-render `register.html` with an `error`
- `database/db.py` — add `get_user_by_email(email)` and `create_user(name, email, password)`
- `templates/register.html` — repopulate `name`/`email` on error (see Templates)

## Files to create
- None

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only — never string-format SQL
- Passwords hashed with `werkzeug.security.generate_password_hash`
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Validate server-side even though the form has `required`/`type="email"`:
  name and email non-empty, password at least 8 characters
- Normalize email (strip whitespace, lowercase) before checking/storing
- Treat a duplicate email as a user-facing error ("An account with that
  email already exists"), not a 500 — check via `get_user_by_email()` before
  insert, and don't rely solely on the `UNIQUE` constraint firing
- On any validation failure, re-render `register.html` with `error` set and
  HTTP 200 (don't redirect, so the message is visible)

## Definition of done
- [ ] Submitting the form with valid name/email/password (8+ chars) creates
      a row in `users` with a hashed password and redirects to `/login`
- [ ] Submitting with an email that already exists shows "An account with
      that email already exists" and does not create a second row
- [ ] Submitting with a password under 8 characters shows a validation
      error and does not create a row
- [ ] Submitting with an empty name or email shows a validation error and
      does not create a row
- [ ] Re-rendered form after an error keeps the previously typed name and
      email in the inputs
- [ ] Password is never stored or displayed in plain text
- [ ] `GET /register` still renders the empty form as before
- [ ] App starts and runs with no errors after the change
