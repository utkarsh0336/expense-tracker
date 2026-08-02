# Spec: Date Filter for Profile Page

## Overview
Step 6 adds a date range filter to the profile page. Today `/profile` always
shows all-time totals, all-time category breakdown, and the 10 most recent
transactions regardless of when they happened. This step lets a user narrow
that view with quick preset pills ("All Time", "This Month", "Last 3 Months",
"Last 6 Months") or an arbitrary custom date range, so the summary stats,
transaction list, and category breakdown all reflect the same selected
window. Filters are applied through query parameters on the existing
`/profile` route — no new page or route is introduced.

## Depends on
- Step 1: Database setup (`expenses.date` column exists)
- Step 3: Login / Logout (`session["user_id"]` is set on login)
- Step 4: Profile page static UI (template structure already in place)
- Step 5: Backend routes for profile page (`database/queries.py` helpers and
  the live `/profile` route already exist — this step extends them)

## Routes
No new routes. The existing `GET /profile` route accepts two mutually
exclusive filtering mechanisms:
- `GET /profile` — unchanged, defaults to the all-time view — logged-in
- `GET /profile?range=<key>` — scoped to a preset window — logged-in
  - Valid `<key>` values: `all`, `month`, `3m`, `6m`
  - An unrecognized or missing `range` value falls back to `all`
- `GET /profile?start=<iso-date>&end=<iso-date>` — scoped to a custom range
  — logged-in
  - Both `start` and `end` must be valid ISO `YYYY-MM-DD` dates with
    `start <= end`, or the whole custom range is ignored and the view falls
    back to `range` (or `all` if that's also absent/invalid)
  - When a valid custom range is applied, no preset pill is shown as active

## Database changes
No database changes. The `expenses.date` column (`TEXT`, ISO `YYYY-MM-DD`)
already supports range filtering with plain string comparison.

## Templates
- **Modify:** `templates/profile.html`
  - Add a filter bar above `.profile-main` containing:
    - Four preset pills (`<a>` links to `/profile?range=<key>`): "All Time",
      "This Month", "Last 3 Months", "Last 6 Months" — the active preset gets
      an `active` class
    - A vertical divider
    - A custom-range `<form method="GET">` with two `<input type="date">`
      fields (`start`, `end`) and an "Apply" submit button
  - Date inputs are always pre-filled with the currently effective bounds
    (empty for "All Time")

## Files to change
- `app.py`
  - `VALID_RANGES = {"all", "month", "3m", "6m"}`
  - `_range_bounds(range_key)` maps a preset key to `(start_date, end_date)`
    ISO strings: `month` = full calendar month (1st to last day, not "so far
    this month" — expenses can be dated later in the month than "today"),
    `3m`/`6m` = rolling N-calendar-month window ending today, `all` =
    `(None, None)`
  - `_subtract_months(d, months)` — calendar-correct month subtraction
    (handles year rollover and short months) using `calendar.monthrange`
  - `_parse_custom_range(start_arg, end_arg)` — validates `?start=`/`?end=`
    as ISO dates with `start <= end`; returns `(None, None)` if either is
    missing, malformed, or reversed
  - `profile()` tries the custom range first; if absent/invalid, falls back
    to the validated `range` preset; passes `current_range`, `filter_start`,
    `filter_end` into the template context alongside the existing vars
- `database/queries.py`
  - `get_summary_stats`, `get_recent_transactions`, `get_category_breakdown`
    each gain optional `start_date=None, end_date=None` parameters
  - When both are `None`, behavior is unchanged (all-time, matching Step 5)
  - When provided, add `AND date >= ? AND date <= ?` to the existing `WHERE
    user_id = ?` clause via a shared `_date_filter_clause()` helper, fully
    parameterised
- `templates/profile.html` — add the filter bar described above
- `static/css/style.css` — pill/divider/date-input/apply-button styles for
  the new filter bar, reusing existing CSS custom properties

## Files to create
No new files.

## New dependencies
No new dependencies (`calendar` is stdlib).

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only via `get_db()`
- Parameterised queries only — never string-format values into SQL, including
  the new date bounds
- Passwords hashed with werkzeug (unaffected by this step, no auth changes)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Both `range` and `start`/`end` query parameters must be validated
  server-side before use — never trust them to build SQL or reflect them
  unescaped; only the normalized, allow-listed `current_range` and
  ISO-parsed `filter_start`/`filter_end` ever reach the template
- Default behavior with no query params must exactly match current Step 5
  behavior, so existing tests in `tests/test_backend_connection.py` keep passing

## Definition of done
- [ ] Visiting `/profile` with no query string shows the same totals as
      today (all-time totals for the logged-in user)
- [ ] Clicking "This Month" reloads with `?range=month`, highlights that
      pill, and shows totals scoped to the full current calendar month
- [ ] Clicking "Last 3 Months" / "Last 6 Months" reloads with `?range=3m` /
      `?range=6m`, highlights the matching pill, and recomputes totals for a
      rolling window ending today
- [ ] Selecting a range with zero matching expenses shows ₹0.00 total spent,
      0 transactions, an empty transaction table, and an empty category
      breakdown — no errors
- [ ] Entering a custom start/end date and clicking Apply reloads with
      `?start=...&end=...`, shows no preset pill as active, pre-fills both
      date inputs with the submitted dates, and scopes all three sections to
      that window
- [ ] Submitting a custom range with start after end, or a malformed date,
      does not error and falls back to the all-time view
- [ ] Manually visiting `/profile?range=bogus-value` does not error and
      falls back to the all-time view with "All Time" shown active
- [ ] All amounts on the page still display the ₹ symbol in every range
