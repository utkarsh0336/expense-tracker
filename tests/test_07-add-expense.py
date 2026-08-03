"""Tests for the Add Expense feature (Step 7 — `.claude/specs/07-add-expense.md`).

Derived strictly from the spec's routes, validation rules, database-change
description, "Tests to write" table, and "Definition of done" checklist —
not from reading app.py's/database/db.py's implementation logic. app.py and
database/db.py were only consulted for structural context (the exact POST
field names `amount`/`category`/`date`/`description` that the endpoint
contract requires callers to use, and this repo's fixture conventions).

Fixtures `app`, `client`, `demo_user_id`, `new_user_id`, and `add_expense`
come from tests/conftest.py. The test-session DB is a real shared sqlite
file (not per-test in-memory), so every test that inserts data uses
`new_user_id` (a fresh, zero-expense user per test) rather than mutating
the shared seeded `demo_user_id` account, to stay independent from other
test files in the suite (see test_backend_connection.py, which hardcodes
the seed user's expense count).
"""

import os
import re
import uuid
from datetime import date

import pytest

from database.db import CATEGORIES, create_expense, get_db
from database.queries import get_category_breakdown, get_summary_stats


# --------------------------------------------------------------------- #
# Small markup helpers (spec-driven, not implementation-driven) — find a
# form field or link by its stable `name=`/`href=` attribute rather than
# asserting an exact rendered string, since attribute order/spacing is an
# implementation detail.
# --------------------------------------------------------------------- #

def _find_field_tag(body, name):
    """Return the opening <input|select|textarea ...> tag whose `name`
    attribute matches, or None."""
    match = re.search(
        rf'<(?:input|select|textarea)\b[^>]*\bname="{re.escape(name)}"[^>]*>',
        body,
    )
    return match.group(0) if match else None


def _find_select_block(body, name):
    """Return the full <select ...>...</select> block for the given
    `name` attribute, or None."""
    match = re.search(
        rf'<select\b[^>]*\bname="{re.escape(name)}"[^>]*>.*?</select>',
        body,
        re.DOTALL,
    )
    return match.group(0) if match else None


def _find_anchor_blocks(body, href_value):
    """All <a ...href="href_value"...>...</a> blocks. A page can contain
    more than one link to the same URL (e.g. a navbar logo link *and* a
    page-specific action link) — return every match so callers can check
    whether *any* of them carries the expected text."""
    return re.findall(
        rf'<a\b[^>]*href="{re.escape(href_value)}"[^>]*>.*?</a>',
        body,
        re.DOTALL,
    )


def _expense_count(user_id):
    conn = get_db()
    try:
        return conn.execute(
            "SELECT COUNT(*) AS cnt FROM expenses WHERE user_id = ?", (user_id,)
        ).fetchone()["cnt"]
    finally:
        conn.close()


VALID_FORM_DATA = {
    "amount": "42.50",
    "category": "Food",
    "date": "2026-03-15",
    "description": "Team lunch",
}


# --------------------------------------------------------------------- #
# Unit tests — create_expense()
# --------------------------------------------------------------------- #

def test_create_expense_valid_data_inserts_row_and_returns_id(new_user_id):
    new_id = create_expense(new_user_id, 42.50, "Food", "2026-03-15", "Team lunch")
    assert isinstance(new_id, int) and new_id > 0, "Expected a new integer row id"

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT user_id, amount, category, date, description FROM expenses WHERE id = ?",
            (new_id,),
        ).fetchone()
    finally:
        conn.close()

    assert row is not None, "Expected create_expense to insert a retrievable row"
    assert row["user_id"] == new_user_id
    assert row["amount"] == 42.50
    assert row["category"] == "Food"
    assert row["date"] == "2026-03-15"
    assert row["description"] == "Team lunch"


def test_create_expense_empty_string_description_stored_as_null(new_user_id):
    new_id = create_expense(new_user_id, 10.00, "Other", "2026-03-16", "")

    conn = get_db()
    try:
        row = conn.execute("SELECT description FROM expenses WHERE id = ?", (new_id,)).fetchone()
    finally:
        conn.close()

    assert row["description"] is None, "Empty description should be stored as NULL, not ''"


def test_create_expense_none_description_stored_as_null(new_user_id):
    new_id = create_expense(new_user_id, 10.00, "Other", "2026-03-17", None)

    conn = get_db()
    try:
        row = conn.execute("SELECT description FROM expenses WHERE id = ?", (new_id,)).fetchone()
    finally:
        conn.close()

    assert row["description"] is None


# --------------------------------------------------------------------- #
# GET /expenses/add — unauthenticated
# --------------------------------------------------------------------- #

def test_get_add_expense_redirects_when_not_logged_in(client):
    resp = client.get("/expenses/add")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


# --------------------------------------------------------------------- #
# GET /expenses/add — authenticated
# --------------------------------------------------------------------- #

def test_get_add_expense_authenticated_returns_200(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    resp = client.get("/expenses/add")
    assert resp.status_code == 200


def test_get_add_expense_form_has_amount_input(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/expenses/add").get_data(as_text=True)
    amount_tag = _find_field_tag(body, "amount")
    assert amount_tag is not None, "Expected a form field named 'amount'"
    assert amount_tag.startswith("<input"), "Amount field should be an <input>"


def test_get_add_expense_form_has_category_select_with_all_seven_categories(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/expenses/add").get_data(as_text=True)
    select_block = _find_select_block(body, "category")
    assert select_block is not None, 'Expected a <select name="category"> element'

    assert len(CATEGORIES) == 7, "Sanity check: spec expects exactly 7 categories"
    for category in CATEGORIES:
        assert f">{category}<" in select_block or f'value="{category}"' in select_block, (
            f"Expected category {category!r} to be listed as a <select> option"
        )

    option_count = select_block.count("<option")
    assert option_count >= len(CATEGORIES), (
        f"Expected at least {len(CATEGORIES)} <option> elements, found {option_count}"
    )


def test_get_add_expense_form_has_date_input_prefilled_with_today(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/expenses/add").get_data(as_text=True)
    date_tag = _find_field_tag(body, "date")
    assert date_tag is not None, "Expected a form field named 'date'"
    assert date_tag.startswith("<input"), "Date field should be an <input>"

    today_iso = date.today().isoformat()
    assert f'value="{today_iso}"' in date_tag, (
        f"Expected the date input pre-filled with today's date ({today_iso})"
    )


def test_get_add_expense_form_has_description_field(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/expenses/add").get_data(as_text=True)
    description_tag = _find_field_tag(body, "description")
    assert description_tag is not None, "Expected a form field named 'description'"


def test_get_add_expense_form_has_cancel_link_to_profile(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/expenses/add").get_data(as_text=True)
    blocks = _find_anchor_blocks(body, "/profile")
    assert any("Cancel" in block for block in blocks), (
        "Expected a 'Cancel' link back to /profile on the add-expense form"
    )


# --------------------------------------------------------------------- #
# POST /expenses/add — unauthenticated
# --------------------------------------------------------------------- #

def test_post_add_expense_redirects_when_not_logged_in_and_inserts_no_row(client):
    conn = get_db()
    try:
        before = conn.execute("SELECT COUNT(*) AS cnt FROM expenses").fetchone()["cnt"]
    finally:
        conn.close()

    resp = client.post("/expenses/add", data=VALID_FORM_DATA)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    conn = get_db()
    try:
        after = conn.execute("SELECT COUNT(*) AS cnt FROM expenses").fetchone()["cnt"]
    finally:
        conn.close()
    assert after == before, "No row should be inserted for an unauthenticated POST"


# --------------------------------------------------------------------- #
# POST /expenses/add — authenticated, valid data
# --------------------------------------------------------------------- #

def test_post_add_expense_valid_data_redirects_to_profile(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post("/expenses/add", data=VALID_FORM_DATA)
    assert resp.status_code == 302
    assert "/profile" in resp.headers["Location"]


def test_post_add_expense_valid_data_inserts_row_with_correct_values(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    client.post("/expenses/add", data=VALID_FORM_DATA)

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT user_id, amount, category, date, description FROM expenses WHERE user_id = ?",
            (new_user_id,),
        ).fetchone()
    finally:
        conn.close()

    assert row is not None, "Expected the valid submission to insert a row"
    assert row["user_id"] == new_user_id
    assert row["amount"] == 42.50
    assert row["category"] == "Food"
    assert row["date"] == "2026-03-15"
    assert row["description"] == "Team lunch"


def test_post_add_expense_appears_alongside_existing_transactions_and_updates_totals(
    client, new_user_id, add_expense
):
    # Spec: "The new expense appears in the seed user's transaction list and
    # summary totals on the next /profile load." Exercised here against an
    # isolated user pre-loaded with its own expense history (rather than the
    # shared, session-scoped demo user) so this test can't disturb the fixed
    # totals other test files assert about the demo account.
    add_expense(new_user_id, 12.50, "Food", "2026-01-01", "Existing coffee")
    add_expense(new_user_id, 35.00, "Transport", "2026-01-03", "Existing metro top-up")

    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    stats_before = get_summary_stats(new_user_id)
    marker = f"pytest-marker-{uuid.uuid4().hex[:8]}"

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "17.25",
            "category": "Entertainment",
            "date": date.today().isoformat(),
            "description": marker,
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    expected_total = round(stats_before["total_spent"] + 17.25, 2)
    assert marker in body, "Newly added expense should appear in the transaction list"
    assert "Existing coffee" in body, "Pre-existing transactions should still be listed"
    assert f"{expected_total:.2f}" in body, "Updated total spent should reflect the new expense"

    stats_after = get_summary_stats(new_user_id)
    assert stats_after["transaction_count"] == stats_before["transaction_count"] + 1
    assert stats_after["total_spent"] == expected_total


def test_post_add_expense_updates_category_breakdown_for_new_user(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "50.00",
            "category": "Shopping",
            "date": date.today().isoformat(),
            "description": "New shoes",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    breakdown = get_category_breakdown(new_user_id)
    assert len(breakdown) == 1
    assert breakdown[0]["name"] == "Shopping"
    assert breakdown[0]["pct"] == 100
    assert "Shopping" in body
    assert "₹50.00" in body


def test_post_add_expense_no_description_succeeds_and_displays_on_profile(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "8.75",
            "category": "Health",
            "date": date.today().isoformat(),
            "description": "",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "₹8.75" in body, "Expense with no description should still display its amount"
    assert "Health" in body

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT description FROM expenses WHERE user_id = ?", (new_user_id,)
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row["description"] is None


# --------------------------------------------------------------------- #
# POST /expenses/add — authenticated, invalid amount
# --------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "bad_amount",
    ["", "0", "-5", "-5.50", "abc", "twelve"],
    ids=["blank", "zero", "negative_int", "negative_float", "non_numeric", "words"],
)
def test_post_add_expense_invalid_amount_redisplays_form_no_row_inserted(client, new_user_id, bad_amount):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": bad_amount,
            "category": "Food",
            "date": date.today().isoformat(),
            "description": "Should not be saved",
        },
    )
    assert resp.status_code == 200, f"Expected form redisplay (200) for invalid amount {bad_amount!r}"
    body = resp.get_data(as_text=True)
    assert "auth-error" in body, "Expected the validation error banner (.auth-error) to be shown"
    assert _expense_count(new_user_id) == 0, f"No row should be inserted for invalid amount {bad_amount!r}"


def test_post_add_expense_amount_field_omitted_entirely_no_row_inserted(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "category": "Food",
            "date": date.today().isoformat(),
            "description": "no amount field at all",
        },
    )
    assert resp.status_code == 200
    assert "auth-error" in resp.get_data(as_text=True)
    assert _expense_count(new_user_id) == 0


# --------------------------------------------------------------------- #
# POST /expenses/add — authenticated, invalid category
# --------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "bad_category",
    ["Groceries", "food", "FOOD", "", "<script>alert(1)</script>"],
    ids=["not_in_list", "lowercase_valid_name", "uppercase_valid_name", "blank", "script_tag"],
)
def test_post_add_expense_invalid_category_redisplays_form_no_row_inserted(client, new_user_id, bad_category):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "20.00",
            "category": bad_category,
            "date": date.today().isoformat(),
            "description": "Should not be saved",
        },
    )
    assert resp.status_code == 200, f"Expected form redisplay (200) for invalid category {bad_category!r}"
    body = resp.get_data(as_text=True)
    assert "auth-error" in body, "Expected the validation error banner (.auth-error) to be shown"
    # Raw request payload must never be reflected unescaped (defends against
    # XSS via a tampered request, since the real form only offers a <select>).
    assert "<script>" not in body
    assert _expense_count(new_user_id) == 0, f"No row should be inserted for invalid category {bad_category!r}"


def test_post_add_expense_category_field_omitted_entirely_no_row_inserted(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "20.00",
            "date": date.today().isoformat(),
            "description": "no category field at all",
        },
    )
    assert resp.status_code == 200
    assert "auth-error" in resp.get_data(as_text=True)
    assert _expense_count(new_user_id) == 0


# --------------------------------------------------------------------- #
# POST /expenses/add — authenticated, invalid date
# --------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "bad_date",
    ["", "not-a-date", "2026-13-01", "2026-02-30", "03/15/2026", "2026-03-15T00:00:00"],
    ids=["blank", "non_date_text", "invalid_month", "invalid_day_for_month", "wrong_format_us", "datetime_not_date"],
)
def test_post_add_expense_invalid_date_redisplays_form_no_row_inserted(client, new_user_id, bad_date):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "20.00",
            "category": "Food",
            "date": bad_date,
            "description": "Should not be saved",
        },
    )
    assert resp.status_code == 200, f"Expected form redisplay (200) for invalid date {bad_date!r}"
    body = resp.get_data(as_text=True)
    assert "auth-error" in body, "Expected the validation error banner (.auth-error) to be shown"
    assert _expense_count(new_user_id) == 0, f"No row should be inserted for invalid date {bad_date!r}"


def test_post_add_expense_date_field_omitted_entirely_no_row_inserted(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "20.00",
            "category": "Food",
            "description": "no date field at all",
        },
    )
    assert resp.status_code == 200
    assert "auth-error" in resp.get_data(as_text=True)
    assert _expense_count(new_user_id) == 0


# --------------------------------------------------------------------- #
# POST /expenses/add — redisplay of previously entered values on error
# --------------------------------------------------------------------- #

def test_post_add_expense_invalid_submission_redisplays_previously_entered_values(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.post(
        "/expenses/add",
        data={
            "amount": "not-a-number",
            "category": "Bills",
            "date": date.today().isoformat(),
            "description": "Keep me on redisplay",
        },
    )
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    amount_tag = _find_field_tag(body, "amount")
    assert amount_tag is not None
    assert 'value="not-a-number"' in amount_tag, (
        "Expected the invalid amount the user typed to be redisplayed for correction"
    )
    assert "Keep me on redisplay" in body, (
        "Expected the previously entered description to be redisplayed"
    )


# --------------------------------------------------------------------- #
# POST /expenses/add — edge cases (parameterised SQL, long input)
# --------------------------------------------------------------------- #

def test_post_add_expense_sql_injection_shaped_description_stored_safely(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    payload = "'; DROP TABLE expenses; --"
    resp = client.post(
        "/expenses/add",
        data={
            "amount": "15.00",
            "category": "Other",
            "date": date.today().isoformat(),
            "description": payload,
        },
    )
    assert resp.status_code == 302, "A parameterised insert should treat this as ordinary text, not SQL"
    assert "/profile" in resp.headers["Location"]

    conn = get_db()
    try:
        # If the injection had executed, this query would itself raise
        # sqlite3.OperationalError: no such table: expenses.
        row = conn.execute(
            "SELECT description FROM expenses WHERE user_id = ?", (new_user_id,)
        ).fetchone()
    finally:
        conn.close()
    assert row["description"] == payload


def test_post_add_expense_very_long_description_stored_in_full(client, new_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    long_description = "x" * 5000
    resp = client.post(
        "/expenses/add",
        data={
            "amount": "5.00",
            "category": "Other",
            "date": date.today().isoformat(),
            "description": long_description,
        },
    )
    assert resp.status_code == 302

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT description FROM expenses WHERE user_id = ?", (new_user_id,)
        ).fetchone()
    finally:
        conn.close()
    assert row["description"] == long_description
    assert len(row["description"]) == 5000


# --------------------------------------------------------------------- #
# profile.html — "+ Add Expense" link (Definition of done)
# --------------------------------------------------------------------- #

def test_profile_shows_add_expense_link(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/profile").get_data(as_text=True)
    blocks = _find_anchor_blocks(body, "/expenses/add")
    assert blocks, "Expected a link on the profile page pointing to /expenses/add"
    assert any("Add Expense" in block for block in blocks), (
        "Expected the /expenses/add link's text to mention 'Add Expense'"
    )


# --------------------------------------------------------------------- #
# add_expense.html — no hardcoded hex colours (Definition of done)
# --------------------------------------------------------------------- #

def test_add_expense_template_has_no_hardcoded_hex_colors():
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    template_path = os.path.join(root_dir, "templates", "add_expense.html")
    assert os.path.isfile(template_path), "Expected templates/add_expense.html to exist"

    with open(template_path, encoding="utf-8") as f:
        content = f.read()

    hex_colors = re.findall(r"#[0-9a-fA-F]{3,8}\b", content)
    assert hex_colors == [], (
        f"add_expense.html should only use CSS variables, found hardcoded hex colours: {hex_colors}"
    )
