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
        assert set(t.keys()) == {"date", "description", "category", "amount"}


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
    user_id = create_user("Brand New", f"new-{uuid.uuid4().hex}@example.com", "password123")

    with client.session_transaction() as sess:
        sess["user_id"] = user_id

    resp = client.get("/profile")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "₹0.00" in body
