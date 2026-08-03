# Spec: Delete Expense

## Overview
Step 9 replaces the `/expenses/<id>/delete` stub with a real route that lets
a logged-in user permanently remove an expense they own. Today the route
just returns the placeholder text "Delete expense — coming in Step 9" and
there is no way to remove a row from the `expenses` table. This step adds a
`POST`-only route (deleting via a bare `GET` link is unsafe — a crawler or
link prefetch could trigger it) guarded by the same auth + ownership pattern
introduced in Step 8's `edit_expense()`, wired to a "Delete" button next to
each row's existing "Edit" link on `/profile`. A JS `confirm()` prompt (added
to `static/js/main.js`) guards against accidental clicks, and a one-time
"Expense deleted" toast — reusing the `.toast`/`.toast-success` styles added
in Step 8 — confirms success. No new template or confirmation page is
needed; the existing Step 5/6 queries already render a correct zero-state
when a user's last expense is removed.

## Depends on
- Step 1: Database setup (`expenses` table and `get_db()` exist)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 5: Backend routes for profile page (`/profile` reads live data, so a
  deleted expense disappears immediately after redirect)
- Step 8: Edit expense (`get_expense_by_id()` ownership-lookup helper,
  `.btn-ghost`/`.btn-ghost-sm` Actions-column button pattern, the
  `.toast`/`.toast-success` CSS and the query-param-stripping logic already
  in `static/js/main.js`)

## Routes
- `POST /expenses/<int:id>/delete` — delete the expense if it exists and
  belongs to the current user, then redirect to `/profile` — logged-in
  (redirect to `/login` if not authenticated; redirect to `/profile` if the
  expense doesn't exist or doesn't belong to the current user). No `GET`
  handler — visiting the URL directly returns Flask's default `405`.

## Database changes
No database changes. The `expenses` table already supports row deletion by
`id`. This step only adds a `delete_expense()` helper — no schema, column,
or constraint changes.

## Templates
- **Create:** none.
- **Modify:** `templates/profile.html` — in the Actions column, add a small
  `<form method="POST" action="{{ url_for('delete_expense', id=tx.id) }}"
  class="delete-form">` with a submit button (`.btn-ghost btn-ghost-sm
  btn-danger`) reading "Delete", placed next to the existing "Edit" link;
  add a second one-time toast block (mirroring the existing `updated` one)
  guarded by `request.args.get('deleted')`, reading "Expense deleted"

## Files to change
- `app.py`
  - Import `delete_expense` from `database.db`
  - Implement `delete_expense(id)` for `POST` only on
    `/expenses/<int:id>/delete`:
    - Auth guard: redirect to `/login` if no `session["user_id"]`
    - Ownership guard: `get_expense_by_id(id, user_id)` (reused from Step 8)
      — redirect to `/profile` if `None` (expense missing or not owned)
    - On a valid, owned expense: call `delete_expense(id, user_id)`, then
      `redirect(url_for('profile', deleted=1))`
- `database/db.py` — add `delete_expense(expense_id, user_id)` —
  parameterised `DELETE FROM expenses WHERE id = ? AND user_id = ?`,
  following the same connect/execute/commit/close pattern as
  `update_expense()`
- `templates/profile.html` — add the delete form/button and the "deleted"
  toast block described above
- `static/css/style.css` — add a `.btn-danger` modifier (combined with
  `.btn-ghost btn-ghost-sm`, e.g. `class="btn-ghost btn-ghost-sm
  btn-danger"`) using the existing `--danger`/`--danger-light` custom
  properties (already defined, used by `.auth-error`) for the Delete
  button's border/text/hover colors; ensure the `<form>` wrapping the
  Delete button doesn't break the Actions cell's existing flex/inline
  layout (Edit link + Delete button need to sit side by side)
- `static/js/main.js` — add a submit listener on `.delete-form` elements
  that shows `confirm("Delete this expense? This cannot be undone.")` and
  calls `event.preventDefault()` if the user cancels; extend the existing
  toast query-param-stripping logic to also strip `deleted` (alongside the
  existing `updated` handling)

## Files to create
None.

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only via `get_db()`
- Parameterised queries only — never string-format values into SQL
- Passwords hashed with werkzeug (unaffected by this step, no auth changes)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- No inline styles, no inline `onclick`/`onsubmit` handlers — the confirm
  dialog is wired up from `static/js/main.js`, not from template markup
- `/expenses/<id>/delete` only accepts `POST` — no `GET` handler, so a bare
  link or crawler can never trigger a deletion
- Ownership must be enforced at the query level: `delete_expense()` filters
  on `user_id`, not just `id` (defense in depth alongside the
  `get_expense_by_id()` guard already run in the view before it's called)
- If the expense doesn't exist or isn't owned by the current user, redirect
  to `/profile` — do not leak whether the id exists for another user, and do
  not raise a 404/500
- On successful delete, redirect (not render) to `/profile` with
  `?deleted=1` so the toast shows exactly once and a page reload doesn't
  attempt to delete again
- `delete_expense()` must call `get_db()` internally and close the
  connection before returning, matching `update_expense()`
- The client-side `confirm()` prompt is a UX safeguard only, not a security
  control — the real protection is the `POST`-only route plus the
  server-side ownership check

## Definition of done
- [ ] Each transaction row on `/profile` shows a "Delete" button next to its
      "Edit" link
- [ ] Clicking "Delete" shows a confirmation dialog before anything happens
- [ ] Canceling the confirmation dialog leaves the expense untouched (no
      request sent, row still present after the page is refreshed)
- [ ] Confirming the dialog deletes the expense and redirects to `/profile`
- [ ] The deleted expense immediately disappears from the transaction list,
      and total spent, transaction count, and category breakdown update to
      match on `/profile`
- [ ] A one-time "Expense deleted" toast appears after a successful delete
      and does not reappear on refresh
- [ ] Visiting `/expenses/<id>/delete` with a `GET` request returns `405`,
      and the row is not deleted
- [ ] Posting to `/expenses/<id>/delete` while logged out redirects to
      `/login`, and the row is not deleted
- [ ] Posting to `/expenses/<id>/delete` for an expense that does not belong
      to the logged-in user redirects to `/profile`, and the row is not
      deleted
- [ ] Deleting a user's last remaining expense leaves `/profile` showing the
      zero-state (₹0.00 total, empty transaction list, empty category
      breakdown) without errors
- [ ] No hex colour values appear in any new CSS — only CSS variables
