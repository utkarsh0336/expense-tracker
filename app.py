import os
import sqlite3

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import create_user, get_db, get_user_by_email, init_db, seed_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key")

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
        return render_template("login.html", error="Invalid email or password.", email=email)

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
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user = {
        "name": "Demo User",
        "email": "demo@spendly.com",
        "initials": "DU",
        "member_since": "March 2026",
    }

    summary = {
        "total_spent": 334.54,
        "transaction_count": 8,
        "top_category": "Bills",
    }

    transactions = [
        {"date": "Aug 1, 2026", "description": "Coffee and bagel", "category": "Food", "amount": 12.50},
        {"date": "Jul 29, 2026", "description": "Weekly grocery shopping", "category": "Food", "amount": 54.30},
        {"date": "Jul 25, 2026", "description": "Birthday gift for a friend", "category": "Other", "amount": 20.00},
        {"date": "Jul 21, 2026", "description": "New running shoes", "category": "Shopping", "amount": 62.75},
        {"date": "Jul 18, 2026", "description": "Movie tickets", "category": "Entertainment", "amount": 15.00},
        {"date": "Jul 15, 2026", "description": "Pharmacy — vitamins", "category": "Health", "amount": 45.00},
        {"date": "Jul 12, 2026", "description": "Electricity bill", "category": "Bills", "amount": 89.99},
        {"date": "Jul 10, 2026", "description": "Metro card top-up", "category": "Transport", "amount": 35.00},
    ]

    categories = [
        {"name": "Bills", "amount": 89.99, "percent": 30},
        {"name": "Food", "amount": 66.80, "percent": 20},
        {"name": "Shopping", "amount": 62.75, "percent": 20},
        {"name": "Health", "amount": 45.00, "percent": 10},
        {"name": "Transport", "amount": 35.00, "percent": 10},
        {"name": "Other", "amount": 20.00, "percent": 10},
        {"name": "Entertainment", "amount": 15.00, "percent": 10},
    ]

    return render_template(
        "profile.html",
        user=user,
        summary=summary,
        transactions=transactions,
        categories=categories,
    )


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
