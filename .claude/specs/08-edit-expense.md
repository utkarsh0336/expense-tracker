# Spec: Edit Expense

## Overview
Step 8 replaces the `/expenses/<id>/edit` stub with a real form that lets a
logged-in user update an existing expense they own. Today the route just
returns the placeholder text "Edit expense — coming in Step 8" and there is
no way to modify a row already in the `expenses` table. This step adds a GET
form pre-filled with the expense's current values and a POST handler that
validates the input, updates the row via a new `update_expense()` helper
(scoped to the owning user), and sends the user back to `/profile`, where the
existing Step 5/6 queries immediately reflect the change. It also adds an
"Edit" link to each row of the transaction table on `/profile` so users can
reach the form, which requires the recent-transactions query to expose each
row's `id`.

## Depends on
- Step 1: Database setup (`expenses` table and `get_db()` exist)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 4: Profile page static UI (`base.html`, form styling patterns from the
  auth pages)
- Step 5: Backend routes for profile page (`/profile` reads live data, so an
  edited expense is visible immediately after redirect)
- Step 7: Add expense (`_validate_expense_form()` validation helper,
  `add_expense.html` form styling patterns, `database.db.CATEGORIES`)

## Routes
- `GET /expenses/<int:id>/edit` — render the edit form pre-filled with the
  expense's current amount, category, date, and description — logged-in
  (redirect to `/login` if not authenticated; redirect to `/profile` if the
  expense doesn't exist or doesn't belong to the current user)
- `POST /expenses/<int:id>/edit` — validate and update the expense, then
  redirect to `/profile` — logged-in (same auth and ownership guards as GET)

## Database changes
No database changes. The `expenses` table already has all required columns
(`id`, `user_id`, `amount`, `category`, `date`, `description`). This step
only adds a lookup helper and an update helper — no schema, column, or
constraint changes.

## Templates
- **Create:** `templates/edit_expense.html` — form extending `base.html`,
  structurally identical to `templates/add_expense.html` (same
  `.auth-section` / `.auth-card` / `.form-group` / `.form-input` layout and
  `.auth-error` banner on validation failure), but fields are pre-filled with
  the expense's existing values instead of blank/today's-date defaults, the
  submit button reads "Save changes", and the form posts to
  `{{ url_for('edit_expense', id=expense.id) }}`; the "Cancel" link goes back
  to `/profile`
- **Modify:** `templates/profile.html` — add an "Actions" column to the
  `.profile-table` header and an "Edit" link in each transaction row pointing
  to `{{ url_for('edit_expense', id=tx.id) }}`

## Files to change
- `app.py`
  - Implement `edit_expense(id)` for both `GET` and `POST` on
    `/expenses/<int:id>/edit`
  - Shared guard: auth check (redirect to `/login` if no `session["user_id"]`),
    then `get_expense_by_id(id, user_id)` — redirect to `/profile` if `None`
    (expense missing or not owned by the current user)
  - `GET`: render `edit_expense.html` with `expense` (the fetched row),
    `categories` from `database.db.CATEGORIES`
  - `POST`: validate `amount`, `category`, `date`, `description` with the
    existing `_validate_expense_form()` helper; on error, redisplay the form
    with an `error` message and the submitted (not the original) values, same
    pattern as `add_expense()`; on success, call `update_expense()` and
    `redirect(url_for('profile'))`
  - `profile()` — pass `tx.id` through into the `transactions` list dicts so
    the template can build per-row edit links
- `database/db.py`
  - Add `get_expense_by_id(expense_id, user_id)` — `SELECT` by `id` filtered
    with `AND user_id = ?` so a user can never fetch another user's expense;
    returns `None` if no match
  - Add `update_expense(expense_id, user_id, amount, category, expense_date,
    description)` — parameterised `UPDATE ... WHERE id = ? AND user_id = ?`,
    following the same connect/execute/commit/close pattern as
    `create_expense()`
- `database/queries.py` — `get_recent_transactions()` — add `id` to the
  `SELECT` column list (no signature change, no behavior change for existing
  callers)
- `templates/profile.html` — add the "Actions" column and "Edit" link
  described above
- `static/css/style.css` — any additional styles for the "Edit" link/button
  in the table row and the new "Actions" header cell, reusing existing CSS
  custom properties (e.g. `.btn-ghost` sizing conventions, `--radius-sm`,
  spacing variables already defined)

## Files to create
- `templates/edit_expense.html`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only via `get_db()`
- Parameterised queries only — never string-format values into SQL
- Passwords hashed with werkzeug (unaffected by this step, no auth changes)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles
- Both `/expenses/<id>/edit` methods require `session.get("user_id")`;
  redirect to `/login` if absent (same guard pattern as `profile()`)
- Ownership must be enforced at the query level: `get_expense_by_id()` and
  `update_expense()` both filter on `user_id`, not just `id`, so a logged-in
  user can never view or modify another user's expense by guessing an id
- If the expense doesn't exist or isn't owned by the current user, redirect
  to `/profile` (do not leak whether the id exists for another user)
- `amount`, `category`, and `date` validation reuses `_validate_expense_form()`
  exactly as in `add_expense()` — amount must be a positive number, category
  must exactly match one of `database.db.CATEGORIES` (rendered as a
  `<select>`), date must be valid ISO `YYYY-MM-DD`
- `description` is optional; trim whitespace and store `NULL` if empty
- On successful update, redirect (not render) to `/profile` so a page reload
  doesn't resubmit the form
- `get_expense_by_id()` and `update_expense()` must call `get_db()`
  internally and close the connection before returning, matching
  `create_expense()`

## Definition of done
- [ ] Visiting `/expenses/<id>/edit` while logged out redirects to `/login`
- [ ] Visiting `/expenses/<id>/edit` for an expense that does not belong to
      the logged-in user redirects to `/profile`
- [ ] Visiting `/expenses/<id>/edit` for an existing, owned expense shows a
      form pre-filled with its current amount, category, date, and
      description
- [ ] Submitting the edit form with valid changes updates the row and
      redirects to `/profile`
- [ ] The updated amount, category, date, and description immediately
      reflect in the transaction list, total spent, and category breakdown
      on `/profile`
- [ ] Submitting with a blank, non-numeric, zero, or negative amount
      redisplays the form with an error and does not change the row
- [ ] Submitting with a category not in `CATEGORIES` redisplays the form with
      an error and does not change the row
- [ ] Submitting with a missing or malformed date redisplays the form with an
      error and does not change the row
- [ ] Submitting with no description succeeds and clears any previous
      description
- [ ] Each row in the transaction list on `/profile` shows an "Edit" link
      that navigates to the correct `/expenses/<id>/edit`
- [ ] No hex colour values appear in `edit_expense.html` or new CSS — only
      CSS variables
