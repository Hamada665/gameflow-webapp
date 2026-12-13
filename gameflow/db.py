"""Database access layer: one PostgreSQL connection per request (psycopg 3)."""
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from flask import current_app, g

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"


def _normalise_url(url):
    # Render and Heroku give "postgres://", libpq prefers "postgresql://"
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def connect(url):
    """Open a new connection returning rows as dictionaries."""
    return psycopg.connect(_normalise_url(url), row_factory=dict_row, autocommit=False)


def get_db():
    """Return the connection bound to the current request."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_URL"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        if db.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
            db.rollback()
        db.close()


def query(sql, params=None, one=False):
    """Run a SELECT and return all rows (or the first one)."""
    with get_db().cursor() as cur:
        cur.execute(sql, params or ())
        rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, params=None, returning=False):
    """Run an INSERT/UPDATE/DELETE inside the current transaction (no commit)."""
    with get_db().cursor() as cur:
        cur.execute(sql, params or ())
        if returning:
            return cur.fetchone()
        return cur.rowcount


def commit():
    get_db().commit()


def rollback():
    get_db().rollback()


def run_sql_file(conn, name):
    """Execute a whole .sql file from the sql/ folder."""
    sql = (SQL_DIR / name).read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def init_app(app):
    app.teardown_appcontext(close_db)
