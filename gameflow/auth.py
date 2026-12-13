"""Authentication, roles and CSRF protection."""
import secrets
from functools import wraps

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash

from .db import query

bp = Blueprint("auth", __name__)

PUBLIC_ENDPOINTS = {"auth.login", "static", "health"}


def load_current_user():
    """Attach the logged-in user (or None) to the request context."""
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = query(
            "SELECT idUtilisateur, login, nomAffiche, role FROM APP_UTILISATEUR WHERE idUtilisateur = %s",
            (user_id,), one=True,
        )


def require_login():
    """Every page needs a session, except the login page and static files."""
    if request.endpoint in PUBLIC_ENDPOINTS or request.endpoint is None:
        return None
    if g.user is None:
        return redirect(url_for("auth.login", next=request.path))
    # Read-only accounts can browse but never modify data
    if request.method == "POST" and g.user["role"] != "admin" and request.endpoint != "auth.logout":
        flash("Le compte démo est en lecture seule : aucune modification possible.", "warning")
        return redirect(request.referrer or url_for("dashboard.index"))
    return None


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
            abort(400, description="Jeton de sécurité invalide, rechargez la page.")


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None or g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@bp.route("/connexion", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard.index"))
    error = None
    if request.method == "POST":
        login_value = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        user = query("SELECT * FROM APP_UTILISATEUR WHERE login = %s", (login_value,), one=True)
        if user is None or not check_password_hash(user["motdepasse"], password):
            error = "Identifiant ou mot de passe incorrect."
        else:
            session.clear()
            session["user_id"] = user["idutilisateur"]
            session.permanent = True
            target = request.args.get("next") or ""
            # Only allow local redirects (open-redirect protection)
            if not target.startswith("/") or target.startswith("//"):
                target = url_for("dashboard.index")
            return redirect(target)
    return render_template("auth/login.html", error=error)


@bp.route("/deconnexion", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
