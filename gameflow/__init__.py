"""GAMEFLOW web application factory."""
import os
from datetime import date, datetime, timedelta
from decimal import Decimal

import psycopg
from flask import Flask, flash, redirect, render_template, request

from . import db
from .auth import bp as auth_bp, check_csrf, csrf_token, load_current_user, require_login


def euro(value):
    """1234.5 -> '1 234,50 €' (French format)."""
    if value is None:
        return "—"
    amount = Decimal(value).quantize(Decimal("0.01"))
    whole, cents = f"{amount:,.2f}".split(".")
    return whole.replace(",", " ") + "," + cents + " €"


def date_fr(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    return str(value)


# Lower-case PostgreSQL column names -> names of the relational model (for display)
_EXTRA_COLUMNS = ["montantLigne", "nbLignesVendues", "chiffreAffaires", "stockTotal", "nbProduits",
                  "prixMoyen", "prixMin", "prixMax"]


def _column_names():
    import json
    from pathlib import Path
    data = json.loads((Path(__file__).resolve().parent.parent / "data" / "access_export.json")
                      .read_text(encoding="utf-8"))
    names = {c for rows in data.values() for c in rows[0].keys()} | set(_EXTRA_COLUMNS)
    return {n.lower(): n for n in names}


COLUMN_NAMES = _column_names()


def val(obj, key, default=""):
    """Read a form value from a DB row (lower-case keys) or a submitted form (camelCase keys)."""
    if not obj:
        return default
    value = obj.get(key)
    if value is None:
        value = obj.get(key.lower())
    return default if value is None else value


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DATABASE_URL=os.environ.get("DATABASE_URL", "postgresql://postgres@localhost:5432/gameflow"),
        MAX_CONTENT_LENGTH=3 * 1024 * 1024,           # 3 MB max for product photos
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("FLASK_ENV") == "production",
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    app.jinja_env.filters["euro"] = euro
    app.jinja_env.filters["date_fr"] = date_fr
    app.jinja_env.filters["colname"] = lambda c: COLUMN_NAMES.get(c, c)
    app.jinja_env.globals["val"] = val

    @app.before_request
    def _security():
        load_current_user()
        check_csrf()
        return require_login()

    @app.context_processor
    def _inject():
        return {"csrf_token": csrf_token, "today": date.today()}

    @app.after_request
    def _headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.errorhandler(psycopg.errors.ForeignKeyViolation)
    def _fk_violation(_err):
        # Same behaviour as Access with referential integrity: the delete is refused
        db.rollback()
        flash("Suppression refusée : cet enregistrement est encore utilisé par d'autres données "
              "(intégrité référentielle).", "error")
        return redirect(request.referrer or "/")

    @app.errorhandler(psycopg.errors.UniqueViolation)
    def _unique_violation(_err):
        db.rollback()
        flash("Cette valeur existe déjà (contrainte d'unicité).", "error")
        return redirect(request.referrer or "/")

    @app.errorhandler(403)
    def _forbidden(_err):
        return render_template("error.html", code=403, message="Accès réservé aux administrateurs."), 403

    @app.errorhandler(404)
    def _not_found(_err):
        return render_template("error.html", code=404, message="Cette page n'existe pas."), 404

    @app.errorhandler(413)
    def _too_large(_err):
        flash("Image trop lourde (3 Mo maximum).", "error")
        return redirect(request.referrer or "/")

    @app.route("/health")
    def health():
        return {"status": "ok"}

    from .views import clients, commandes, dashboard, logistique, produits, requetes, stock
    app.register_blueprint(auth_bp)
    for module in (dashboard, clients, produits, commandes, stock, logistique, requetes):
        app.register_blueprint(module.bp)

    return app
