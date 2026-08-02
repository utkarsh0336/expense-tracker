import os
import sys
import uuid

import pytest

# tests/ has no __init__.py, so pytest won't put the project root on
# sys.path by itself — do it explicitly so `import app` / `import database`
# work regardless of where pytest is invoked from.
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import database.db as db  # noqa: E402


@pytest.fixture(scope="session", name="app")
def app_fixture(tmp_path_factory):
    # Redirect DB_PATH to a throwaway file before app.py is ever imported —
    # app.py runs init_db()/seed_db() as an import-time side effect, which
    # would otherwise seed/mutate the real expense_tracker.db in the repo root.
    db.DB_PATH = str(tmp_path_factory.mktemp("db") / "test_expense_tracker.db")

    import app as flask_app_module  # deferred: only after DB_PATH is patched

    flask_app_module.app.config.update(TESTING=True)
    return flask_app_module.app


@pytest.fixture()
def demo_user_id(app):
    return db.get_user_by_email("demo@spendly.com")["id"]


@pytest.fixture()
def new_user_id(app):
    email = f"fixture-{uuid.uuid4().hex}@example.com"
    return db.create_user("Fixture User", email, "password123")


@pytest.fixture()
def add_expense(app):
    def _add(user_id, amount, category, date_str, description=""):
        conn = db.get_db()
        try:
            conn.execute(
                """
                INSERT INTO expenses (user_id, amount, category, date, description)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, amount, category, date_str, description),
            )
            conn.commit()
        finally:
            conn.close()
    return _add
