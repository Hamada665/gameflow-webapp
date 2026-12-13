"""Test fixtures: every test runs on a freshly loaded copy of the GAMEFLOW database."""
import os
import re

import pytest

from gameflow import create_app
from gameflow.seed import init_database

TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@localhost:5432/gameflow_test")


@pytest.fixture()
def app():
    init_database(TEST_URL, admin_password="admin-pass", demo_password="demo-pass", reset=True)
    app = create_app({"TESTING": True, "DATABASE_URL": TEST_URL, "SECRET_KEY": "test"})
    yield app


@pytest.fixture()
def client(app):
    return app.test_client()


def _token(client, path="/connexion"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


class Session:
    """Logged-in test client that adds the CSRF token to every POST."""

    def __init__(self, client, login, password):
        self.client = client
        token = _token(client)
        resp = client.post("/connexion", data={"login": login, "password": password, "csrf_token": token})
        assert resp.status_code == 302, "login failed"
        # The session is regenerated at login, so a fresh CSRF token is needed
        self.token = _token(client, "/")

    def get(self, path, **kw):
        return self.client.get(path, **kw)

    def post(self, path, data=None, **kw):
        data = dict(data or {})
        data["csrf_token"] = self.token
        return self.client.post(path, data=data, **kw)


@pytest.fixture()
def admin(client):
    return Session(client, "admin", "admin-pass")


@pytest.fixture()
def demo(client):
    return Session(client, "demo", "demo-pass")


@pytest.fixture()
def db(app):
    """Direct SQL access for assertions."""
    from gameflow.db import connect
    conn = connect(TEST_URL)
    yield conn
    conn.close()


def scalar(conn, sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
    conn.commit()
    return list(row.values())[0] if row else None
