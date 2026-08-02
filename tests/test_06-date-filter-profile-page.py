"""
Tests for Step 6 — Date Filter for Profile Page.

Spec: .claude/specs/06-date-filter-profile-page.md

These tests treat the spec as the contract:
- `GET /profile` (no params) must keep behaving exactly like the all-time
  view (Step 5).
- `GET /profile?range=<all|month|3m|6m>` scopes summary/transactions/
  category-breakdown to a preset window; an unrecognized/missing value
  falls back to "all".
- `GET /profile?start=<iso>&end=<iso>` scopes to a custom window when both
  dates are valid ISO `YYYY-MM-DD` with start <= end; otherwise the custom
  range is ignored and the view falls back to `range` (or "all").
- Only the normalized, allow-listed `current_range` / ISO-parsed
  `filter_start` / `filter_end` may ever reach the template — raw query
  values must never be reflected unescaped, and no combination of bad
  input may 500.

Expected date-window boundaries (month / rolling 3m / 6m) are computed
independently in this file from the spec's stated algorithm (calendar
month; rolling N-calendar-month window ending today, calendar-correct via
`calendar.monthrange`) rather than imported from `app.py`, so these tests
remain a check on behavior, not a mirror of the implementation.
"""

import calendar
import re
from datetime import date, timedelta

import pytest

from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)

# Preset keys named explicitly in the spec's Routes section.
VALID_RANGE_KEYS = {"all", "month", "3m", "6m"}


# --------------------------------------------------------------------- #
# Test helpers (independent re-implementation of the spec's date rules)
# --------------------------------------------------------------------- #

def _login(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id


def _shift_months(d, delta):
    """Calendar-correct month shift (handles year rollover & short months),
    per spec's `_subtract_months` description."""
    month_index = d.month - 1 + delta
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _current_month_bounds():
    """Full calendar month (1st to last day) containing today."""
    today = date.today()
    start = today.replace(day=1)
    end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    return start, end


def _rolling_window_bounds(months):
    """Rolling N-calendar-month window ending today."""
    today = date.today()
    return _shift_months(today, -months), today


def _pill_tag(body, range_key):
    """Locate the <a> pill link whose href points at ?range=<range_key>."""
    pattern = rf'<a\b[^>]*href="[^"]*[?&]range={re.escape(range_key)}(?:&[^"]*)?"[^>]*>'
    match = re.search(pattern, body)
    assert match, f"expected a preset pill <a> link with href containing range={range_key}"
    return match.group(0)


def _pill_is_active(body, range_key):
    tag = _pill_tag(body, range_key)
    class_match = re.search(r'class="([^"]*)"', tag)
    classes = class_match.group(1).split() if class_match else []
    return "active" in classes


def _input_tag(body, name):
    match = re.search(rf'<input\b[^>]*name="{name}"[^>]*>', body)
    assert match, f'expected an <input> tag with name="{name}"'
    return match.group(0)


def _input_value(body, name):
    tag = _input_tag(body, name)
    value_match = re.search(r'value="([^"]*)"', tag)
    return value_match.group(1) if value_match else ""


# --------------------------------------------------------------------- #
# Auth guard
# --------------------------------------------------------------------- #

def test_profile_redirects_when_not_authenticated(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


@pytest.mark.parametrize(
    "query_string",
    ["", "?range=month", "?range=3m", "?range=6m", "?start=2026-01-01&end=2026-01-31"],
)
def test_profile_redirects_when_not_authenticated_regardless_of_filter(client, query_string):
    resp = client.get(f"/profile{query_string}")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


# --------------------------------------------------------------------- #
# Default behavior (no query params) must match all-time / Step 5
# --------------------------------------------------------------------- #

def test_profile_no_query_params_matches_all_time(client, new_user_id, add_expense):
    add_expense(new_user_id, 15.00, "Food", "2020-06-15", "old-one")

    _login(client, new_user_id)
    body_default = client.get("/profile").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)

    assert body_default == body_all, "default view must be identical to ?range=all"
    assert "old-one" in body_default
    assert "₹15.00" in body_default


def test_profile_default_view_has_all_time_pill_active(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile").get_data(as_text=True)
    assert _pill_is_active(body, "all")
    for key in VALID_RANGE_KEYS - {"all"}:
        assert not _pill_is_active(body, key)


def test_profile_default_view_date_inputs_are_empty(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile").get_data(as_text=True)
    assert _input_value(body, "start") == ""
    assert _input_value(body, "end") == ""


# --------------------------------------------------------------------- #
# Preset range: all
# --------------------------------------------------------------------- #

def test_profile_range_all_includes_everything_regardless_of_date(client, new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2020-01-01", "very-old")
    add_expense(new_user_id, 20.00, "Food", "2099-12-31", "far-future")

    _login(client, new_user_id)
    resp = client.get("/profile?range=all")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "very-old" in body
    assert "far-future" in body
    assert "₹30.00" in body


def test_profile_all_time_date_inputs_are_empty(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile?range=all").get_data(as_text=True)
    assert _input_value(body, "start") == ""
    assert _input_value(body, "end") == ""


# --------------------------------------------------------------------- #
# Preset range: month (full calendar month, not "so far this month")
# --------------------------------------------------------------------- #

def test_profile_range_month_includes_full_calendar_month_only(client, new_user_id, add_expense):
    start, end = _current_month_bounds()

    add_expense(new_user_id, 10.00, "Food", start.isoformat(), "first-of-month")
    add_expense(new_user_id, 20.00, "Food", end.isoformat(), "last-of-month")
    add_expense(new_user_id, 30.00, "Food", (start - timedelta(days=1)).isoformat(), "prev-month")
    add_expense(new_user_id, 40.00, "Food", (end + timedelta(days=1)).isoformat(), "next-month")

    _login(client, new_user_id)
    resp = client.get("/profile?range=month")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    # last-of-month may be "in the future" relative to a real clock — the
    # spec explicitly requires it still counts as part of "This Month".
    assert "first-of-month" in body
    assert "last-of-month" in body
    assert "prev-month" not in body
    assert "next-month" not in body
    assert "₹30.00" in body  # 10 + 20


def test_profile_month_range_date_inputs_prefilled_with_month_bounds(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile?range=month").get_data(as_text=True)
    start, end = _current_month_bounds()
    assert _input_value(body, "start") == start.isoformat()
    assert _input_value(body, "end") == end.isoformat()


# --------------------------------------------------------------------- #
# Preset ranges: 3m / 6m (rolling N-calendar-month window ending today)
# --------------------------------------------------------------------- #

@pytest.mark.parametrize("range_key, months", [("3m", 3), ("6m", 6)])
def test_profile_range_rolling_window_includes_and_excludes(
    client, new_user_id, add_expense, range_key, months
):
    window_start, window_end = _rolling_window_bounds(months)

    add_expense(new_user_id, 10.00, "Food", window_start.isoformat(), "at-window-start")
    add_expense(
        new_user_id, 20.00, "Food", (window_start - timedelta(days=1)).isoformat(), "before-window"
    )
    add_expense(new_user_id, 30.00, "Food", window_end.isoformat(), "at-window-end-today")
    add_expense(
        new_user_id, 40.00, "Food", (window_end + timedelta(days=1)).isoformat(), "after-window-tomorrow"
    )

    _login(client, new_user_id)
    resp = client.get(f"/profile?range={range_key}")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "at-window-start" in body
    assert "at-window-end-today" in body
    assert "before-window" not in body
    assert "after-window-tomorrow" not in body
    assert "₹40.00" in body  # 10 + 30


@pytest.mark.parametrize("range_key, months", [("3m", 3), ("6m", 6)])
def test_profile_rolling_range_date_inputs_prefilled_with_window_bounds(
    client, demo_user_id, range_key, months
):
    _login(client, demo_user_id)
    body = client.get(f"/profile?range={range_key}").get_data(as_text=True)
    start, end = _rolling_window_bounds(months)
    assert _input_value(body, "start") == start.isoformat()
    assert _input_value(body, "end") == end.isoformat()


def test_profile_range_3m_and_6m_differ_for_expense_between_them(client, new_user_id, add_expense):
    # An expense ~4.5 months old: inside the 6m window, outside the 3m window.
    mid_point = _shift_months(date.today(), -4)
    add_expense(new_user_id, 77.00, "Food", mid_point.isoformat(), "mid-range-expense")

    _login(client, new_user_id)
    body_3m = client.get("/profile?range=3m").get_data(as_text=True)
    body_6m = client.get("/profile?range=6m").get_data(as_text=True)

    assert "mid-range-expense" not in body_3m
    assert "mid-range-expense" in body_6m


# --------------------------------------------------------------------- #
# Zero-match / empty-state behavior
# --------------------------------------------------------------------- #

def test_profile_range_zero_matches_shows_empty_state(client, new_user_id, add_expense):
    outside_date = (_current_month_bounds()[0] - timedelta(days=10)).isoformat()
    add_expense(new_user_id, 99.00, "Food", outside_date, "outside-month")

    _login(client, new_user_id)
    resp = client.get("/profile?range=month")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "₹0.00" in body
    assert "outside-month" not in body

    # Independent oracle: the underlying query-layer helpers must agree.
    start, end = _current_month_bounds()
    stats = get_summary_stats(new_user_id, start_date=start.isoformat(), end_date=end.isoformat())
    assert stats["transaction_count"] == 0
    assert stats["total_spent"] == 0
    assert stats["top_category"] == "—"
    assert (
        get_recent_transactions(new_user_id, start_date=start.isoformat(), end_date=end.isoformat())
        == []
    )
    assert (
        get_category_breakdown(new_user_id, start_date=start.isoformat(), end_date=end.isoformat())
        == []
    )


def test_profile_new_user_all_time_zero_state(client, new_user_id):
    _login(client, new_user_id)
    resp = client.get("/profile?range=all")
    assert resp.status_code == 200
    assert "₹0.00" in resp.get_data(as_text=True)


def test_profile_category_breakdown_scoped_to_selected_range(client, new_user_id, add_expense):
    start, _end = _current_month_bounds()
    add_expense(new_user_id, 50.00, "Groceries", start.isoformat())
    add_expense(new_user_id, 999.00, "Vacation", (start - timedelta(days=60)).isoformat())

    _login(client, new_user_id)
    body = client.get("/profile?range=month").get_data(as_text=True)
    assert "Groceries" in body
    assert "Vacation" not in body


def test_profile_transactions_within_range_are_newest_first(client, new_user_id, add_expense):
    start, end = _current_month_bounds()
    add_expense(new_user_id, 10.00, "Food", start.isoformat(), "older-in-range")
    add_expense(new_user_id, 20.00, "Food", end.isoformat(), "newer-in-range")

    _login(client, new_user_id)
    body = client.get("/profile?range=month").get_data(as_text=True)
    assert body.index("newer-in-range") < body.index("older-in-range")


# --------------------------------------------------------------------- #
# Custom date range: ?start=&end=
# --------------------------------------------------------------------- #

def test_profile_custom_range_valid_filters_correctly(client, new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-01-01", "in-range")
    add_expense(new_user_id, 20.00, "Food", "2026-02-01", "out-of-range")

    _login(client, new_user_id)
    resp = client.get("/profile?start=2026-01-01&end=2026-01-31")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "in-range" in body
    assert "out-of-range" not in body
    assert "₹10.00" in body


def test_profile_custom_range_boundaries_are_inclusive(client, new_user_id, add_expense):
    add_expense(new_user_id, 12.50, "Food", "2026-03-15", "single-day-match")
    add_expense(new_user_id, 99.00, "Food", "2026-03-16", "next-day-excluded")

    _login(client, new_user_id)
    resp = client.get("/profile?start=2026-03-15&end=2026-03-15")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "single-day-match" in body
    assert "next-day-excluded" not in body
    assert "₹12.50" in body


def test_profile_custom_range_no_preset_pill_active(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile?start=2026-01-01&end=2026-01-31").get_data(as_text=True)
    for key in VALID_RANGE_KEYS:
        assert not _pill_is_active(body, key), f"'{key}' pill must not be active during a custom range"


def test_profile_custom_range_date_inputs_prefilled_with_submitted_dates(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile?start=2026-01-01&end=2026-01-31").get_data(as_text=True)
    assert _input_value(body, "start") == "2026-01-01"
    assert _input_value(body, "end") == "2026-01-31"


def test_profile_custom_range_start_after_end_falls_back_to_all(client, demo_user_id):
    _login(client, demo_user_id)
    body_bad = client.get("/profile?start=2026-02-01&end=2026-01-01").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_bad == body_all


@pytest.mark.parametrize(
    "start,end",
    [
        ("not-a-date", "2026-01-01"),
        ("2026-01-01", "not-a-date"),
        ("2026-13-40", "2026-01-31"),  # invalid month/day
        ("01/15/2026", "2026-01-31"),  # wrong format (US slash format)
        ("2026-02-30", "2026-03-01"),  # calendar date that never exists (Feb has no 30th)
    ],
)
def test_profile_custom_range_malformed_dates_fall_back_to_all(client, demo_user_id, start, end):
    _login(client, demo_user_id)
    body_bad = client.get(
        "/profile", query_string={"start": start, "end": end}
    ).get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_bad == body_all


def test_profile_custom_range_missing_start_falls_back_to_all(client, demo_user_id):
    _login(client, demo_user_id)
    body_partial = client.get("/profile?end=2026-01-31").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_partial == body_all


def test_profile_custom_range_missing_end_falls_back_to_all(client, demo_user_id):
    _login(client, demo_user_id)
    body_partial = client.get("/profile?start=2026-01-01").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_partial == body_all


def test_profile_custom_range_empty_string_values_fall_back_to_all(client, demo_user_id):
    _login(client, demo_user_id)
    body_bad = client.get("/profile?start=&end=").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_bad == body_all


def test_profile_invalid_custom_range_falls_back_to_range_param_not_all(client, new_user_id, add_expense):
    start, _end = _current_month_bounds()
    add_expense(new_user_id, 25.00, "Food", start.isoformat(), "in-this-month")
    add_expense(new_user_id, 75.00, "Food", (start - timedelta(days=5)).isoformat(), "prev-month-only")

    _login(client, new_user_id)
    body_bad_custom_with_range = client.get(
        "/profile", query_string={"range": "month", "start": "bad-date", "end": "2026-01-01"}
    ).get_data(as_text=True)
    body_month_only = client.get("/profile?range=month").get_data(as_text=True)

    assert body_bad_custom_with_range == body_month_only
    assert "in-this-month" in body_bad_custom_with_range
    assert "prev-month-only" not in body_bad_custom_with_range


# --------------------------------------------------------------------- #
# Bogus / unrecognized `range` values
# --------------------------------------------------------------------- #

def test_profile_bogus_range_value_falls_back_to_all_and_shows_active(client, demo_user_id):
    _login(client, demo_user_id)
    resp = client.get("/profile?range=bogus-value")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert _pill_is_active(body, "all")
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body == body_all


@pytest.mark.parametrize(
    "bogus_range",
    ["", "ALL", "Month", "12m", "0", "none", "3M", "6M", "week", "year", "all "],
)
def test_profile_unrecognized_range_values_fall_back_to_all(client, demo_user_id, bogus_range):
    _login(client, demo_user_id)
    resp = client.get("/profile", query_string={"range": bogus_range})
    assert resp.status_code == 200
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert resp.get_data(as_text=True) == body_all


def test_profile_range_very_long_bogus_value_does_not_error(client, demo_user_id):
    _login(client, demo_user_id)
    resp = client.get("/profile", query_string={"range": "x" * 5000})
    assert resp.status_code == 200
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert resp.get_data(as_text=True) == body_all


# --------------------------------------------------------------------- #
# Active pill reflects current_range (allow-listed only)
# --------------------------------------------------------------------- #

@pytest.mark.parametrize("range_key", sorted(VALID_RANGE_KEYS))
def test_profile_active_pill_matches_selected_range(client, demo_user_id, range_key):
    _login(client, demo_user_id)
    body = client.get(f"/profile?range={range_key}").get_data(as_text=True)
    assert _pill_is_active(body, range_key)
    for other in VALID_RANGE_KEYS - {range_key}:
        assert not _pill_is_active(body, other)


# --------------------------------------------------------------------- #
# Query params must never reach SQL/template unescaped, and must never 500
# --------------------------------------------------------------------- #

def test_profile_range_sql_injection_attempt_falls_back_safely(client, demo_user_id):
    _login(client, demo_user_id)
    malicious = "all'; DROP TABLE expenses; --"
    resp = client.get("/profile", query_string={"range": malicious})
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert malicious not in body

    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body == body_all


@pytest.mark.parametrize(
    "bad_start",
    [
        "2026-01-01' OR '1'='1",
        "'; DROP TABLE expenses; --",
        "<script>alert(1)</script>",
    ],
)
def test_profile_custom_range_injection_attempts_are_ignored_safely(client, demo_user_id, bad_start):
    _login(client, demo_user_id)
    resp = client.get("/profile", query_string={"start": bad_start, "end": "2026-01-01"})
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert bad_start not in body

    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body == body_all


def test_profile_after_malicious_query_expenses_table_still_intact(client, demo_user_id):
    # If the injection attempt above ever mutated SQL, the expenses table
    # (and the demo user's own totals) would be gone/corrupted afterward.
    _login(client, demo_user_id)
    client.get("/profile", query_string={"range": "all'; DROP TABLE expenses; --"})

    stats_after = get_summary_stats(demo_user_id)
    resp = client.get("/profile?range=all")
    assert resp.status_code == 200
    assert f"{stats_after['total_spent']:.2f}" in resp.get_data(as_text=True)


# --------------------------------------------------------------------- #
# The rupee (₹) symbol must appear in every range, including edge cases
# --------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "query_string",
    ["", "?range=all", "?range=month", "?range=3m", "?range=6m", "?range=bogus",
     "?start=2026-01-01&end=2026-01-31"],
)
def test_profile_rupee_symbol_present_in_every_range(client, demo_user_id, query_string):
    _login(client, demo_user_id)
    resp = client.get(f"/profile{query_string}")
    assert resp.status_code == 200
    assert "₹" in resp.get_data(as_text=True)


def test_profile_rupee_symbol_present_in_zero_state(client, new_user_id):
    _login(client, new_user_id)
    resp = client.get("/profile?range=month")
    assert resp.status_code == 200
    assert "₹" in resp.get_data(as_text=True)


# --------------------------------------------------------------------- #
# Filter-bar UI structure (spec's Templates section)
# --------------------------------------------------------------------- #

def test_profile_preset_pill_labels_appear_in_expected_order(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile").get_data(as_text=True)
    labels = ["All Time", "This Month", "Last 3 Months", "Last 6 Months"]
    positions = [body.index(label) for label in labels]
    assert positions == sorted(positions), (
        "expected preset pills in spec-defined order: "
        "All Time, This Month, Last 3 Months, Last 6 Months"
    )


def test_profile_custom_range_form_has_apply_button(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile").get_data(as_text=True)
    assert "Apply" in body


def test_profile_custom_range_form_has_date_inputs_named_start_and_end(client, demo_user_id):
    _login(client, demo_user_id)
    body = client.get("/profile").get_data(as_text=True)
    start_tag = _input_tag(body, "start")
    end_tag = _input_tag(body, "end")
    assert 'type="date"' in start_tag
    assert 'type="date"' in end_tag
