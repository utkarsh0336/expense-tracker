# Spec: Add Expense

## Overview
Step 7 replaces the `/expenses/add` stub with a real form that lets a logged-in
user record a new expense. Today the route just returns the placeholder text
"Add expense — coming in Step 7" and there is no way to get new data into the
`expenses` table outside of `seed_db()`. This step adds a GET form and a POST
handler that validates the input, inserts the row via a new `create_expense()`
helper, and sends the user back to `/profile`, where the existing Step 5/6
queries immediately pick up the new row — no changes to those queries are
needed.

## Depends on
- Step 1: Database setup (`expenses` table and `get_db()` exist)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 4: Profile page static UI (`base.html`, form styling patterns from the
  auth pages)
- Step 5: Backend routes for profile page (`/profile` reads live data, so a
  newly added expense is visible immediately after redirect)

## Routes
- `GET /expenses/add` — render the add-expense form, pre-filled with today's
  date — logged-in (redirect to `/login` if not authenticated)
- `POST /expenses/add` — validate and insert the new expense, then redirect
  to `/profile` — logged-in (redirect to `/login` if not authenticated)

## Database changes
No database changes. The `expenses` table already has all required columns
(`user_id`, `amount`, `category`, `date`, `description`). This step only adds
an insert helper — no schema, column, or constraint changes.

## Templates
- **Create:** `templates/add_expense.html` — form extending `base.html` with
  fields for amount, category, date, and description, styled with the
  existing `.form-group` / `.form-input` classes used by `register.html` and
  `login.html`; shows a validation error banner (reusing the `.auth-error`
  pattern) when the form is redisplayed after an invalid submission; includes
  a "Cancel" link back to `/profile`
- **Modify:** `templates/profile.html` — add an "+ Add Expense" link/button
  (e.g. near the user card or stats row) pointing to
  `{{ url_for('add_expense') }}`

## Files to change
- `app.py`
  - Implement `add_expense()` for both `GET` and `POST` on `/expenses/add`
  - `GET`: auth guard, then render `add_expense.html` with `date` defaulted
    to today's ISO date and `categories` passed from `database.db.CATEGORIES`
  - `POST`: auth guard, then validate `amount`, `category`, `date`,
    `description`; on error, redisplay the form with an `error` message and
    the previously entered values (same pattern as `register()`); on
    success, call `create_expense()` and `redirect(url_for('profile'))`
- `database/db.py` — add `create_expense(user_id, amount, category, date,
  description)`, following the same connect/insert/commit/close pattern as
  `create_user()`
- `templates/profile.html` — add the "+ Add Expense" link described above
- `static/css/style.css` — any additional styles needed for the select input
  and the "+ Add Expense" button/link, reusing existing CSS custom properties
  (e.g. `.btn-primary` / `.btn-submit` variants, `--radius-sm`, spacing
  variables already defined)

## Files to create
- `templates/add_expense.html`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only via `get_db()`
- Parameterised queries only — never string-format values into SQL
- Passwords hashed with werkzeug (unaffected by this step, no auth changes)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles
- Both `/expenses/add` methods require `session.get("user_id")`; redirect to
  `/login` if absent (same guard pattern as `profile()`)
- `amount` must parse as a positive number (> 0); reject blank, non-numeric,
  zero, or negative values with a redisplayed form and error message
- `category` must exactly match one of `database.db.CATEGORIES` (case
  sensitive, since category dot/badge CSS classes key off the exact name via
  `{{ category|lower }}`); reject anything else — render the category field
  as a `<select>` populated from `CATEGORIES` so invalid values can only come
  from a tampered request
- `date` must be a valid ISO `YYYY-MM-DD` date (native `<input type="date">`
  submits this format); reject malformed values with a redisplayed form and
  error message — no restriction on past vs. future dates (the existing
  `seed_db()` data already relies on dates elsewhere in the current month)
- `description` is optional; trim whitespace and store `NULL` if empty
- On successful insert, redirect (not render) to `/profile` so a page reload
  doesn't resubmit the form
- `create_expense()` must call `get_db()` internally and close the connection
  before returning, matching `create_user()`

## Tests to write

### Unit tests
File: `tests/test_add_expense.py`

| Function | Input | Expected output |
|---|---|---|
| `create_expense` | valid `user_id`, amount, category, date, description | row inserted with matching values; returns new `id` |
| `create_expense` | empty/`None` description | row inserted with `description` = `NULL` |

### Route tests
`GET /expenses/add` — unauthenticated:
- Redirects to `/login` (302)

`GET /expenses/add` — authenticated:
- Returns 200
- Form contains an input for amount, a `<select>` listing all 7 categories,
  a date input pre-filled with today's date, and a description field

`POST /expenses/add` — unauthenticated:
- Redirects to `/login` (302), no row inserted

`POST /expenses/add` — authenticated, valid data:
- Redirects to `/profile` (302)
- The new expense appears in the seed user's transaction list and summary
  totals on the next `/profile` load

`POST /expenses/add` — authenticated, invalid data (each independently):
- Missing/zero/negative/non-numeric amount → 200, form redisplayed with an
  error, no row inserted
- Category not in `CATEGORIES` → 200, form redisplayed with an error, no row
  inserted
- Missing or malformed date → 200, form redisplayed with an error, no row
  inserted

## Definition of done
- [ ] Visiting `/expenses/add` while logged out redirects to `/login`
- [ ] Visiting `/expenses/add` while logged in shows a form with amount,
      category, date (defaulted to today), and description fields
- [ ] Submitting the form with valid data redirects to `/profile`
- [ ] The newly added expense immediately appears in the transaction list,
      updated total spent, and category breakdown on `/profile`
- [ ] Submitting with a blank or non-numeric amount redisplays the form with
      an error and does not create a row
- [ ] Submitting with a negative or zero amount redisplays the form with an
      error and does not create a row
- [ ] Submitting with a missing or malformed date redisplays the form with an
      error and does not create a row
- [ ] Submitting with no description succeeds and the expense still displays
      correctly on `/profile`
- [ ] The profile page shows a visible "+ Add Expense" link that navigates to
      `/expenses/add`
- [ ] No hex colour values appear in `add_expense.html` — only CSS variables
