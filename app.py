import calendar
import math
import os
import sqlite3
from datetime import date, datetime

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import (
    CATEGORIES,
    create_expense,
    create_user,
    delete_expense as db_delete_expense,
    get_db,
    get_expense_by_id,
    get_user_by_email,
    init_db,
    seed_db,
    update_expense,
)
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")


def _initials(name):
    parts = name.split()
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def _format_display_date(iso_date):
    d = datetime.strptime(iso_date, "%Y-%m-%d")
    return f"{d.strftime('%b')} {d.day}, {d.year}"


VALID_RANGES = {"all", "month", "3m", "6m"}
ROLLING_MONTH_WINDOWS = {"3m": 3, "6m": 6}


def _subtract_months(d, months):
    month_index = d.month - 1 - months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _range_bounds(range_key):
    today = date.today()
    if range_key == "month":
        # Calendar month, not "so far this month" — expenses can be dated
        # anywhere in the month (seed_db() dates some in the future relative
        # to "today"), so the window must cover the whole month to include them.
        start = today.replace(day=1)
        end = date(
            today.year, today.month, calendar.monthrange(today.year, today.month)[1]
        )
        return start.isoformat(), end.isoformat()
    if range_key in ROLLING_MONTH_WINDOWS:
        start = _subtract_months(today, ROLLING_MONTH_WINDOWS[range_key])
        return start.isoformat(), today.isoformat()
    return None, None  # "all"


def _parse_custom_range(start_arg, end_arg):
    # native <input type="date"> always submits ISO YYYY-MM-DD regardless of locale display
    if not start_arg or not end_arg:
        return None, None
    try:
        start_d = datetime.strptime(start_arg, "%Y-%m-%d").date()
        end_d = datetime.strptime(end_arg, "%Y-%m-%d").date()
    except ValueError:
        return None, None
    if start_d > end_d:
        return None, None
    return start_d.isoformat(), end_d.isoformat()


def _validate_expense_form(amount_raw, category, expense_date):
    try:
        amount = float(amount_raw)
    except ValueError:
        amount = None

    if amount is None or not math.isfinite(amount) or amount <= 0:
        return None, "Enter an amount greater than 0."
    if category not in CATEGORIES:
        return None, "Select a valid category."
    try:
        datetime.strptime(expense_date, "%Y-%m-%d")
    except ValueError:
        return None, "Enter a valid date."
    return amount, None


with app.app_context():
    init_db()
    seed_db()


@app.context_processor
def inject_current_user():
    if session.get("user_id"):
        return {"current_user_name": "Demo User"}
    return {}


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #


@app.route("/")
def landing():
    if session.get("user_id"):
        return redirect(url_for("profile"))
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    error = None
    if not name:
        error = "Name is required."
    elif not email:
        error = "Email is required."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    elif get_user_by_email(email) is not None:
        error = "An account with that email already exists."

    if error:
        return render_template("register.html", error=error, name=name, email=email)

    try:
        create_user(name, email, password)
    except sqlite3.IntegrityError:
        return render_template(
            "register.html",
            error="An account with that email already exists.",
            name=name,
            email=email,
        )

    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = get_user_by_email(email)
    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template(
            "login.html", error="Invalid email or password.", email=email
        )

    session["user_id"] = user["id"]
    return redirect(url_for("profile"))


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("landing"))


@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    user_data = get_user_by_id(user_id)
    if user_data is None:
        session.clear()
        return redirect(url_for("login"))

    user = {
        "name": user_data["name"],
        "email": user_data["email"],
        "initials": _initials(user_data["name"]),
        "member_since": user_data["member_since"],
    }

    custom_start, custom_end = _parse_custom_range(
        request.args.get("start", "").strip(), request.args.get("end", "").strip()
    )
    if custom_start is not None:
        current_range = None  # no preset pill is active while a custom range is applied
        start_date, end_date = custom_start, custom_end
    else:
        current_range = request.args.get("range", "all")
        if current_range not in VALID_RANGES:
            current_range = "all"
        start_date, end_date = _range_bounds(current_range)

    # --- SECTION: summary stats (subagent 2) ---
    summary = get_summary_stats(user_id, start_date=start_date, end_date=end_date)

    # --- SECTION: transaction history (subagent 1) ---
    transactions = [
        {
            "id": t["id"],
            "date": _format_display_date(t["date"]),
            "description": t["description"],
            "category": t["category"],
            "amount": t["amount"],
        }
        for t in get_recent_transactions(
            user_id, start_date=start_date, end_date=end_date
        )
    ]

    # --- SECTION: category breakdown (subagent 3) ---
    categories = [
        {"name": c["name"], "amount": c["amount"], "percent": c["pct"]}
        for c in get_category_breakdown(
            user_id, start_date=start_date, end_date=end_date
        )
    ]

    return render_template(
        "profile.html",
        user=user,
        summary=summary,
        transactions=transactions,
        categories=categories,
        current_range=current_range,
        filter_start=start_date or "",
        filter_end=end_date or "",
    )


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    if request.method == "GET":
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            amount="",
            category="",
            expense_date=date.today().isoformat(),
            description="",
        )

    amount_raw = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    amount, error = _validate_expense_form(amount_raw, category, expense_date)

    if error:
        return render_template(
            "add_expense.html",
            categories=CATEGORIES,
            error=error,
            amount=amount_raw,
            category=category,
            expense_date=expense_date,
            description=description,
        )

    create_expense(user_id, amount, category, expense_date, description)
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    expense = get_expense_by_id(id, user_id)
    if expense is None:
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template(
            "edit_expense.html",
            categories=CATEGORIES,
            expense=expense,
            amount=f"{expense['amount']:.2f}",
            category=expense["category"],
            expense_date=expense["date"],
            description=expense["description"] or "",
        )

    amount_raw = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    amount, error = _validate_expense_form(amount_raw, category, expense_date)

    if error:
        return render_template(
            "edit_expense.html",
            categories=CATEGORIES,
            expense=expense,
            error=error,
            amount=amount_raw,
            category=category,
            expense_date=expense_date,
            description=description,
        )

    update_expense(id, user_id, amount, category, expense_date, description)
    return redirect(url_for("profile", updated=1))


@app.route("/expenses/<int:id>/delete", methods=["POST"])
def delete_expense(id):
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    expense = get_expense_by_id(id, user_id)
    if expense is None:
        return redirect(url_for("profile"))

    db_delete_expense(id, user_id)
    return redirect(url_for("profile", deleted=1))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
