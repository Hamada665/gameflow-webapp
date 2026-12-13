"""Orders: list, invoice, creation with several lines, shipping, delivery."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import query, rollback
from ..services import (ORDER_STATUSES, BusinessError, cancel_order, create_order, deliver_order,
                        parse_lines, ship_order, to_date, to_int)

bp = Blueprint("commandes", __name__, url_prefix="/commandes")


@bp.route("/")
def index():
    status = request.args.get("statut", "")
    q = request.args.get("q", "").strip()
    where, params = [], []
    if status in ORDER_STATUSES:
        where.append("C.statutCommande = %s")
        params.append(status)
    if q:
        if q.isdigit():
            where.append("C.idCommande = %s")
            params.append(int(q))
        else:
            where.append("(CL.nomClient ILIKE %s OR CL.prenomClient ILIKE %s)")
            params += [f"%{q}%", f"%{q}%"]
    orders = query(
        f"""SELECT C.*, CL.nomClient, CL.prenomClient,
                   COALESCE(SUM(LC.quantiteCommande * LC.prixVenteUnitaire), 0) AS total,
                   COUNT(LC.idProduit) AS nb_lignes
            FROM COMMANDE C JOIN CLIENT CL ON CL.idClient = C.idClient
            LEFT JOIN LIGNE_COMMANDE LC ON LC.idCommande = C.idCommande
            {('WHERE ' + ' AND '.join(where)) if where else ''}
            GROUP BY C.idCommande, CL.nomClient, CL.prenomClient
            ORDER BY C.dateCommande DESC, C.idCommande DESC""", params,
    )
    counts = {r["statutcommande"]: r["n"] for r in query(
        "SELECT statutCommande, COUNT(*) AS n FROM COMMANDE GROUP BY statutCommande")}
    return render_template("commandes/index.html", orders=orders, statuses=ORDER_STATUSES, status=status,
                           q=q, counts=counts)


@bp.route("/<int:order_id>")
def detail(order_id):
    order = query(
        """SELECT C.*, CL.* FROM COMMANDE C JOIN CLIENT CL ON CL.idClient = C.idClient
           WHERE C.idCommande = %s""", (order_id,), one=True,
    )
    if order is None:
        abort(404)
    # Same joins as query R15 (invoice of an order)
    lines = query(
        """SELECT P.idProduit, P.nomProduit, P.idCategorie, LC.quantiteCommande, LC.prixVenteUnitaire,
                  LC.quantiteCommande * LC.prixVenteUnitaire AS montantLigne
           FROM LIGNE_COMMANDE LC JOIN PRODUIT P ON P.idProduit = LC.idProduit
           WHERE LC.idCommande = %s ORDER BY P.nomProduit""", (order_id,),
    )
    delivery = query("SELECT * FROM LIVRAISON WHERE idCommande = %s", (order_id,), one=True)
    warehouses = []
    if order["statutcommande"] in ("En préparation", "Précommande"):
        # For each warehouse: can it ship every line of the order?
        for w in query("SELECT * FROM ENTREPOT ORDER BY idEntrepot"):
            ok = True
            for line in lines:
                s = query("SELECT quantiteDisponible FROM STOCK WHERE idProduit = %s AND idEntrepot = %s",
                          (line["idproduit"], w["identrepot"]), one=True)
                if not s or s["quantitedisponible"] < line["quantitecommande"]:
                    ok = False
            warehouses.append({**w, "ok": ok})
    total = sum(l["montantligne"] for l in lines)
    return render_template("commandes/detail.html", o=order, lines=lines, delivery=delivery, total=total,
                           warehouses=warehouses)


@bp.route("/nouvelle", methods=["GET", "POST"])
def create():
    clients = query("SELECT idClient, nomClient, prenomClient FROM CLIENT ORDER BY nomClient, prenomClient")
    products = query(
        """SELECT P.idProduit, P.nomProduit, P.prixVente,
                  COALESCE((SELECT SUM(quantiteDisponible) FROM STOCK S WHERE S.idProduit = P.idProduit), 0) AS stock
           FROM PRODUIT P ORDER BY P.nomProduit"""
    )
    if request.method == "POST":
        f = request.form
        try:
            lines = parse_lines(f.getlist("idProduit"), f.getlist("quantite"), f.getlist("prix"), "Prix unitaire")
            order_id = create_order(
                to_int(f.get("idClient"), "Client"), to_date(f.get("dateCommande"), "Date"),
                f.get("statutCommande"), lines,
            )
            flash(f"Commande n°{order_id} enregistrée.", "success")
            return redirect(url_for("commandes.detail", order_id=order_id))
        except BusinessError as err:
            rollback()
            flash(str(err), "error")
    preset_client = request.args.get("client", type=int)
    return render_template("commandes/form.html", clients=clients, products=products,
                           preset_client=preset_client, default_date=date.today().isoformat())


@bp.route("/<int:order_id>/expedier", methods=["POST"])
def ship(order_id):
    try:
        ship_order(order_id, to_int(request.form.get("idEntrepot"), "Entrepôt"),
                   to_date(request.form.get("date") or date.today().isoformat(), "Date"))
        flash("Commande expédiée : stock mis à jour et livraison créée.", "success")
    except BusinessError as err:
        rollback()
        flash(str(err), "error")
    return redirect(url_for("commandes.detail", order_id=order_id))


@bp.route("/<int:order_id>/livrer", methods=["POST"])
def deliver(order_id):
    try:
        deliver_order(order_id, to_date(request.form.get("date") or date.today().isoformat(), "Date"))
        flash("Livraison confirmée.", "success")
    except BusinessError as err:
        rollback()
        flash(str(err), "error")
    return redirect(url_for("commandes.detail", order_id=order_id))


@bp.route("/<int:order_id>/annuler", methods=["POST"])
def cancel(order_id):
    try:
        cancel_order(order_id)
        flash("Commande annulée.", "success")
    except BusinessError as err:
        rollback()
        flash(str(err), "error")
    return redirect(url_for("commandes.detail", order_id=order_id))
