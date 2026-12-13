"""Authentication, roles and CSRF."""


def test_pages_require_login(client):
    resp = client.get("/commandes/")
    assert resp.status_code == 302
    assert "/connexion" in resp.headers["Location"]


def test_wrong_password_is_refused(client):
    from conftest import _token
    resp = client.post("/connexion", data={"login": "admin", "password": "nope", "csrf_token": _token(client)})
    assert resp.status_code == 200
    assert "incorrect" in resp.get_data(as_text=True)


def test_post_without_csrf_is_rejected(admin):
    resp = admin.client.post("/clients/nouveau", data={"nomClient": "X"})
    assert resp.status_code == 400


def test_demo_account_is_read_only(demo, db):
    from conftest import scalar
    assert demo.get("/").status_code == 200
    resp = demo.post("/clients/nouveau", data={
        "nomClient": "Hack", "prenomClient": "Er", "emailClient": "hack@example.com"})
    assert resp.status_code == 302
    assert scalar(db, "SELECT COUNT(*) FROM CLIENT") == 25


def test_demo_can_log_out(demo):
    resp = demo.post("/deconnexion")
    assert resp.status_code == 302
    assert demo.get("/").status_code == 302


def test_open_redirect_is_blocked(client):
    from conftest import _token
    resp = client.post("/connexion?next=https://evil.example",
                       data={"login": "admin", "password": "admin-pass", "csrf_token": _token(client)})
    assert resp.headers["Location"] == "/"


def test_passwords_are_hashed(db):
    from conftest import scalar
    stored = scalar(db, "SELECT motDePasse FROM APP_UTILISATEUR WHERE login = 'admin'")
    assert stored != "admin-pass" and len(stored) > 50
