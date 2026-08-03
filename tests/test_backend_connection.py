import uuid
from datetime import date

from database.db import create_user, get_db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

# --------------------------------------------------------------------- #
# get_user_by_id
# --------------------------------------------------------------------- #


def test_get_user_by_id_valid(demo_user_id):
    user = get_user_by_id(demo_user_id)
    assert user is not None
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"
    # seeded "just now" by seed_db(), so member_since is this month/year
    assert user["member_since"] == date.today().strftime("%B %Y")


def test_get_user_by_id_missing(app):
    assert get_user_by_id(999999) is None


# --------------------------------------------------------------------- #
# get_summary_stats
# --------------------------------------------------------------------- #


def test_get_summary_stats_with_expenses(new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-01-01")
    add_expense(new_user_id, 20.00, "Bills", "2026-01-02")
    add_expense(new_user_id, 30.00, "Bills", "2026-01-03")

    stats = get_summary_stats(new_user_id)
    assert stats["total_spent"] == 60.00
    assert stats["transaction_count"] == 3
    assert stats["top_category"] == "Bills"  # 50.00 > 10.00


def test_get_summary_stats_no_expenses(new_user_id):
    assert get_summary_stats(new_user_id) == {
        "total_spent": 0,
        "transaction_count": 0,
        "top_category": "—",
    }


# --------------------------------------------------------------------- #
# get_recent_transactions
# --------------------------------------------------------------------- #


def test_get_recent_transactions_newest_first(new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-01-01", "first")
    add_expense(new_user_id, 20.00, "Food", "2026-01-03", "third")
    add_expense(new_user_id, 15.00, "Food", "2026-01-02", "second")

    txs = get_recent_transactions(new_user_id)
    assert [t["description"] for t in txs] == ["third", "second", "first"]
    for t in txs:
        assert set(t.keys()) == {"id", "date", "description", "category", "amount"}


def test_get_recent_transactions_no_expenses(new_user_id):
    assert get_recent_transactions(new_user_id) == []


# --------------------------------------------------------------------- #
# get_category_breakdown
# --------------------------------------------------------------------- #


def test_get_category_breakdown_sums_to_100(new_user_id, add_expense):
    add_expense(new_user_id, 60.00, "Bills", "2026-01-01")
    add_expense(new_user_id, 40.00, "Food", "2026-01-02")

    breakdown = get_category_breakdown(new_user_id)
    assert [c["name"] for c in breakdown] == ["Bills", "Food"]  # amount desc
    assert sum(c["pct"] for c in breakdown) == 100
    assert all(isinstance(c["pct"], int) for c in breakdown)


def test_get_category_breakdown_no_expenses(new_user_id):
    assert get_category_breakdown(new_user_id) == []


# --------------------------------------------------------------------- #
# GET /profile
# --------------------------------------------------------------------- #


def test_profile_redirects_when_not_logged_in(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_profile_authenticated_seed_user(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    # Compute expectations dynamically from whatever is actually seeded,
    # rather than hardcoding a fixed total — seed_db()'s sample data can
    # change independently of this test.
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT SUM(amount) AS total, COUNT(*) AS cnt FROM expenses WHERE user_id = ?",
            (demo_user_id,),
        ).fetchone()
    finally:
        conn.close()
    expected_total = round(row["total"], 2)
    expected_count = row["cnt"]

    resp = client.get("/profile")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)

    assert "Demo User" in body
    assert "demo@spendly.com" in body
    assert "₹" in body
    assert f"{expected_total:.2f}" in body

    stats = get_summary_stats(demo_user_id)
    assert stats["transaction_count"] == expected_count == 8
    assert stats["top_category"] == "Bills"

    # newest-first ordering: most recent transaction's description appears
    # before the oldest one's in the rendered HTML
    txs = get_recent_transactions(demo_user_id)
    assert body.index(txs[0]["description"]) < body.index(txs[-1]["description"])

    breakdown = get_category_breakdown(demo_user_id)
    assert len(breakdown) == 7
    for cat in breakdown:
        assert cat["name"] in body
    assert sum(c["pct"] for c in breakdown) == 100


def test_profile_new_user_has_zero_state(client):
    user_id = create_user(
        "Brand New", f"new-{uuid.uuid4().hex}@example.com", "password123"
    )

    with client.session_transaction() as sess:
        sess["user_id"] = user_id

    resp = client.get("/profile")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "₹0.00" in body


# --------------------------------------------------------------------- #
# Date-filtered query functions (Step 6)
# --------------------------------------------------------------------- #


def test_get_summary_stats_date_range_filters_expenses(new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-01-01")
    add_expense(new_user_id, 20.00, "Bills", "2026-01-15")
    add_expense(new_user_id, 30.00, "Bills", "2026-02-01")  # outside window

    stats = get_summary_stats(
        new_user_id, start_date="2026-01-01", end_date="2026-01-31"
    )
    assert stats["total_spent"] == 30.00
    assert stats["transaction_count"] == 2
    assert stats["top_category"] == "Bills"


def test_get_summary_stats_date_range_boundaries_inclusive(new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-01-01")  # exactly start_date
    add_expense(new_user_id, 20.00, "Food", "2026-01-31")  # exactly end_date

    stats = get_summary_stats(
        new_user_id, start_date="2026-01-01", end_date="2026-01-31"
    )
    assert stats["total_spent"] == 30.00
    assert stats["transaction_count"] == 2


def test_get_summary_stats_date_range_no_match(new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-02-01")

    assert get_summary_stats(
        new_user_id, start_date="2026-01-01", end_date="2026-01-31"
    ) == {
        "total_spent": 0,
        "transaction_count": 0,
        "top_category": "—",
    }


def test_get_recent_transactions_date_range_filters_out_of_window(
    new_user_id, add_expense
):
    add_expense(new_user_id, 10.00, "Food", "2026-01-01", "in-range-old")
    add_expense(new_user_id, 20.00, "Food", "2026-01-15", "in-range-new")
    add_expense(new_user_id, 30.00, "Food", "2026-02-01", "out-of-range")

    txs = get_recent_transactions(
        new_user_id, start_date="2026-01-01", end_date="2026-01-31"
    )
    assert [t["description"] for t in txs] == ["in-range-new", "in-range-old"]


def test_get_recent_transactions_date_range_respects_limit(new_user_id, add_expense):
    for day in range(1, 13):  # 12 expenses, all within January
        add_expense(new_user_id, 5.00, "Food", f"2026-01-{day:02d}")

    txs = get_recent_transactions(
        new_user_id, start_date="2026-01-01", end_date="2026-01-31"
    )
    assert len(txs) == 10


def test_get_recent_transactions_date_range_no_match(new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-02-01")
    assert (
        get_recent_transactions(
            new_user_id, start_date="2026-01-01", end_date="2026-01-31"
        )
        == []
    )


def test_get_category_breakdown_date_range_recomputes_percentages(
    new_user_id, add_expense
):
    add_expense(new_user_id, 60.00, "Bills", "2026-01-01")
    add_expense(new_user_id, 40.00, "Food", "2026-01-02")
    add_expense(new_user_id, 100.00, "Transport", "2026-02-01")  # outside window

    breakdown = get_category_breakdown(
        new_user_id, start_date="2026-01-01", end_date="2026-01-31"
    )
    assert [c["name"] for c in breakdown] == ["Bills", "Food"]
    assert sum(c["pct"] for c in breakdown) == 100


def test_get_category_breakdown_date_range_single_category(new_user_id, add_expense):
    add_expense(new_user_id, 50.00, "Food", "2026-01-01")

    breakdown = get_category_breakdown(
        new_user_id, start_date="2026-01-01", end_date="2026-01-31"
    )
    assert len(breakdown) == 1
    assert breakdown[0]["pct"] == 100


def test_get_category_breakdown_date_range_no_match(new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-02-01")
    assert (
        get_category_breakdown(
            new_user_id, start_date="2026-01-01", end_date="2026-01-31"
        )
        == []
    )


# --------------------------------------------------------------------- #
# GET /profile?range=... (Step 6)
# --------------------------------------------------------------------- #


def test_profile_range_all_matches_default(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body_default = client.get("/profile").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_default == body_all


def test_profile_range_month_shows_seed_totals(client, demo_user_id, app):
    import app as flask_app_module  # deferred: app already imported by the `app` fixture

    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    start_date, end_date = flask_app_module._range_bounds("month")
    stats_month = get_summary_stats(
        demo_user_id, start_date=start_date, end_date=end_date
    )
    stats_all = get_summary_stats(demo_user_id)
    # seed_db() dates every sample expense within the current month
    assert stats_month == stats_all

    resp = client.get("/profile?range=month")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert f"{stats_all['total_spent']:.2f}" in body


def test_profile_range_3m_scopes_correctly(client, demo_user_id, app):
    import app as flask_app_module  # deferred: app already imported by the `app` fixture

    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    start_date, end_date = flask_app_module._range_bounds("3m")
    expected_stats = get_summary_stats(
        demo_user_id, start_date=start_date, end_date=end_date
    )

    resp = client.get("/profile?range=3m")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert f"{expected_stats['total_spent']:.2f}" in body


def test_profile_range_6m_scopes_correctly(client, demo_user_id, app):
    import app as flask_app_module  # deferred: app already imported by the `app` fixture

    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    start_date, end_date = flask_app_module._range_bounds("6m")
    expected_stats = get_summary_stats(
        demo_user_id, start_date=start_date, end_date=end_date
    )

    resp = client.get("/profile?range=6m")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert f"{expected_stats['total_spent']:.2f}" in body


def test_profile_range_zero_matches_shows_empty_state(client):
    user_id = create_user(
        "No Expenses In Range", f"norange-{uuid.uuid4().hex}@example.com", "password123"
    )

    with client.session_transaction() as sess:
        sess["user_id"] = user_id

    resp = client.get("/profile?range=month")
    assert resp.status_code == 200
    assert "₹0.00" in resp.get_data(as_text=True)


def test_profile_bogus_range_falls_back_to_all(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body_bogus = client.get("/profile?range=bogus-value").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_bogus == body_all


def test_profile_active_pill_reflects_current_range(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    all_keys = {"all", "month", "3m", "6m"}
    for key in all_keys:
        body = client.get(f"/profile?range={key}").get_data(as_text=True)
        assert f'href="/profile?range={key}" class="range-pill active"' in body
        for other in all_keys - {key}:
            assert (
                f'href="/profile?range={other}" class="range-pill active"' not in body
            )


def test_profile_bogus_range_shows_all_time_active(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/profile?range=bogus-value").get_data(as_text=True)
    assert 'href="/profile?range=all" class="range-pill active"' in body


def test_profile_rupee_symbol_present_across_ranges(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    for key in ["all", "month", "3m", "6m", "bogus-value"]:
        body = client.get(f"/profile?range={key}").get_data(as_text=True)
        assert "₹" in body


# --------------------------------------------------------------------- #
# GET /profile?start=&end= — custom date range (Step 6)
# --------------------------------------------------------------------- #


def test_profile_custom_range_filters_by_dates(client, new_user_id, add_expense):
    add_expense(new_user_id, 10.00, "Food", "2026-01-01", "in-range")
    add_expense(new_user_id, 20.00, "Food", "2026-02-01", "out-of-range")

    with client.session_transaction() as sess:
        sess["user_id"] = new_user_id

    resp = client.get("/profile?start=2026-01-01&end=2026-01-31")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "in-range" in body
    assert "out-of-range" not in body
    assert "₹10.00" in body


def test_profile_custom_range_no_preset_active(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/profile?start=2026-01-01&end=2026-01-31").get_data(as_text=True)
    for key in ("all", "month", "3m", "6m"):
        assert f'href="/profile?range={key}" class="range-pill active"' not in body


def test_profile_custom_range_inputs_reflect_submitted_dates(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body = client.get("/profile?start=2026-01-01&end=2026-01-31").get_data(as_text=True)
    assert 'name="start" class="date-input" value="2026-01-01"' in body
    assert 'name="end" class="date-input" value="2026-01-31"' in body


def test_profile_custom_range_start_after_end_falls_back_to_all(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body_bad = client.get("/profile?start=2026-02-01&end=2026-01-01").get_data(
        as_text=True
    )
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_bad == body_all


def test_profile_custom_range_malformed_date_falls_back_to_all(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body_bad = client.get("/profile?start=not-a-date&end=2026-01-01").get_data(
        as_text=True
    )
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_bad == body_all


def test_profile_custom_range_missing_end_ignored(client, demo_user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = demo_user_id

    body_partial = client.get("/profile?start=2026-01-01").get_data(as_text=True)
    body_all = client.get("/profile?range=all").get_data(as_text=True)
    assert body_partial == body_all
