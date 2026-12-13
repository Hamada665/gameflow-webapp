"""Clients: list, search, create, edit, delete, order history."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import commit, execute, query, rollback
from ..services import BusinessError, require

bp = Blueprint("clients", __name__, url_prefix="/clients")


def _form_values():
    f = request.form
    email = require(f.get("emailClient"), "L'email").lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise BusinessError("Adresse email invalide.")
    return (
        require(f.get("nomClient"), "Le nom"),
        require(f.get("prenomClient"), "Le prénom"),
        email,
        (f.get("telephoneClient") or "").strip() or None,
        (f.get("adresseClient") or "").strip() or None,
    )


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    sql = """SELECT CL.*, COUNT(DISTINCT C.idCommande) AS nb_commandes,
                    COALESCE(SUM(CASE WHEN C.statutCommande <> 'Annulée'
                                 THEN LC.quantiteCommande * LC.prixVenteUnitaire END), 0) AS total
             FROM CLIENT CL
             LEFT JOIN COMMANDE C ON C.idClient = CL.idClient
             LEFT JOIN LIGNE_COMMANDE LC ON LC.idCommande = C.idCommande"""
    params = []
    if q:
        sql += """ WHERE CL.nomClient ILIKE %s OR CL.prenomClient ILIKE %s OR CL.emailClient ILIKE %s
                   OR (CL.prenomClient || ' ' || CL.nomClient) ILIKE %s"""
        params = [f"%{q}%"] * 4
    sql += " GROUP BY CL.idClient ORDER BY CL.nomClient, CL.prenomClient"
    return render_template("clients/index.html", clients=query(sql, params), q=q)


@bp.route("/<int:client_id>")
def detail(client_id):
    client = query("SELECT * FROM CLIENT WHERE idClient = %s", (client_id,), one=True)
    if client is None:
        abort(404)
    orders = query(
        """SELECT C.*, COALESCE(SUM(LC.quantiteCommande * LC.prixVenteUnitaire), 0) AS total,
                  COUNT(LC.idProduit) AS nb_lignes, L.statutLivraison
           FROM COMMANDE C
           LEFT JOIN LIGNE_COMMANDE LC ON LC.idCommande = C.idCommande
           LEFT JOIN LIVRAISON L ON L.idCommande = C.idCommande
           WHERE C.idClient = %s
           GROUP BY C.idCommande, L.statutLivraison ORDER BY C.dateCommande DESC""",
        (client_id,),
    )
    spent = sum(o["total"] for o in orders if o["statutcommande"] != "Annulée")
    return render_template("clients/detail.html", client=client, orders=orders, spent=spent)


@bp.route("/nouveau", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        try:
            row = execute(
                """INSERT INTO CLIENT (nomClient, prenomClient, emailClient, telephoneClient, adresseClient)
                   VALUES (%s, %s, %s, %s, %s) RETURNING idClient""",
                _form_values(), returning=True,
            )
            commit()
            flash("Client ajouté.", "success")
            return redirect(url_for("clients.detail", client_id=row["idclient"]))
        except BusinessError as err:
            rollback()
            flash(str(err), "error")
    return render_template("clients/form.html", client=request.form, title="Nouveau client")


@bp.route("/<int:client_id>/modifier", methods=["GET", "POST"])
def edit(client_id):
    client = query("SELECT * FROM CLIENT WHERE idClient = %s", (client_id,), one=True)
    if client is None:
        abort(404)
    if request.method == "POST":
        try:
            execute(
                """UPDATE CLIENT SET nomClient = %s, prenomClient = %s, emailClient = %s,
                   telephoneClient = %s, adresseClient = %s WHERE idClient = %s""",
                (*_form_values(), client_id),
            )
            commit()
            flash("Client modifié.", "success")
            return redirect(url_for("clients.detail", client_id=client_id))
        except BusinessError as err:
            rollback()
            flash(str(err), "error")
            client = request.form
    return render_template("clients/form.html", client=client, title="Modifier le client", client_id=client_id)


@bp.route("/<int:client_id>/supprimer", methods=["POST"])
def delete(client_id):
    # A client with orders is protected by referential integrity (see R21)
    execute("DELETE FROM CLIENT WHERE idClient = %s", (client_id,))
    commit()
    flash("Client supprimé.", "success")
    return redirect(url_for("clients.index"))
