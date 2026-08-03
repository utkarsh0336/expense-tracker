from datetime import datetime

from database.db import get_db


def _date_filter_clause(start_date, end_date):
    if start_date is None or end_date is None:
        return "", ()
    return " AND date >= ? AND date <= ?", (start_date, end_date)


def get_user_by_id(user_id):
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    created_at = datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S")
    return {
        "name": row["name"],
        "email": row["email"],
        "member_since": created_at.strftime("%B %Y"),
    }


def get_summary_stats(user_id, start_date=None, end_date=None):
    clause, date_params = _date_filter_clause(start_date, end_date)
    params = (user_id,) + date_params

    conn = get_db()
    try:
        totals = conn.execute(
            f"""
            SELECT COALESCE(SUM(amount), 0) AS total_spent,
                   COUNT(*) AS transaction_count
            FROM expenses
            WHERE user_id = ?{clause}
            """,
            params,
        ).fetchone()

        top = conn.execute(
            f"""
            SELECT category
            FROM expenses
            WHERE user_id = ?{clause}
            GROUP BY category
            ORDER BY SUM(amount) DESC, category ASC
            LIMIT 1
            """,
            params,
        ).fetchone()
    finally:
        conn.close()

    return {
        "total_spent": round(totals["total_spent"], 2),
        "transaction_count": totals["transaction_count"],
        "top_category": top["category"] if top is not None else "—",
    }


def get_recent_transactions(user_id, limit=10, start_date=None, end_date=None):
    clause, date_params = _date_filter_clause(start_date, end_date)
    params = (user_id,) + date_params + (limit,)

    conn = get_db()
    try:
        rows = conn.execute(
            f"""
            SELECT id, date, description, category, amount
            FROM expenses
            WHERE user_id = ?{clause}
            ORDER BY date DESC, id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    finally:
        conn.close()

    return [dict(row) for row in rows]


def get_category_breakdown(user_id, start_date=None, end_date=None):
    clause, date_params = _date_filter_clause(start_date, end_date)
    params = (user_id,) + date_params

    conn = get_db()
    try:
        rows = conn.execute(
            f"""
            SELECT category, SUM(amount) AS total
            FROM expenses
            WHERE user_id = ?{clause}
            GROUP BY category
            ORDER BY total DESC, category ASC
            """,
            params,
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return []

    grand_total = sum(row["total"] for row in rows)

    breakdown = []
    for row in rows:
        share = (row["total"] / grand_total) * 100
        # CSS only defines .profile-bar-10..100 (static/css/style.css:721-730) —
        # no .profile-bar-0, and .category-bar-fill has no default width, so a
        # 0%-rounded category would render as a FULL-width bar, not empty.
        # Floor every category at 10 and let the largest absorb the remainder.
        pct = max(10, round(share / 10) * 10)
        breakdown.append(
            {
                "name": row["category"],
                "amount": round(row["total"], 2),
                "pct": pct,
            }
        )

    remainder = 100 - sum(item["pct"] for item in breakdown)
    if remainder != 0:
        breakdown[0]["pct"] += remainder  # breakdown[0] is the largest (sorted DESC)

    return breakdown
