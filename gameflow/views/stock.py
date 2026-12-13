"""Stock: quantities per warehouse, alerts, movements, manual adjustments."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..db import query, rollback
from ..services import BusinessError, adjust_stock, to_int

bp = Blueprint("stock", __name__, url_prefix="/stock")


@bp.route("/")
def index():
    warehouses = query("SELECT * FROM ENTREPOT ORDER BY idEntrepot")
    only_alerts = request.args.get("alertes") == "1"
    cat = request.args.get("categorie", type=int)
    rows = query(
        """SELECT P.idProduit, P.nomProduit, P.idCategorie, P.stockMinimum, P.prixVente, CA.nomCategorie,
                  COALESCE(SUM(S.quantiteDisponible), 0) AS total,
                  JSON_OBJECT_AGG(COALESCE(S.idEntrepot, 0), S.quantiteDisponible) AS par_entrepot
           FROM PRODUIT P
           JOIN CATEGORIE CA ON CA.idCategorie = P.idCategorie
           LEFT JOIN STOCK S ON S.idProduit = P.idProduit
           WHERE (%s::int IS NULL OR P.idCategorie = %s::int)
           GROUP BY P.idProduit, CA.nomCategorie
           ORDER BY (COALESCE(SUM(S.quantiteDisponible), 0) < P.stockMinimum) DESC, P.nomProduit""",
        (cat, cat),
    )
    if only_alerts:
        rows = [r for r in rows if r["total"] < r["stockminimum"]]
    value = query(
        """SELECT COALESCE(SUM(S.quantiteDisponible * P.prixVente), 0) AS valeur,
                  COALESCE(SUM(S.quantiteDisponible), 0) AS unites
           FROM STOCK S JOIN PRODUIT P ON P.idProduit = S.idProduit""", one=True,
    )
    by_warehouse = query(
        """SELECT E.idEntrepot, E.nomEntrepot, E.villeEntrepot, COALESCE(SUM(S.quantiteDisponible), 0) AS unites,
                  COUNT(S.idStock) AS references
           FROM ENTREPOT E LEFT JOIN STOCK S ON S.idEntrepot = E.idEntrepot
           GROUP BY E.idEntrepot ORDER BY E.idEntrepot"""
    )
    categories = query("SELECT * FROM CATEGORIE ORDER BY idCategorie")
    nb_alerts = sum(1 for r in query(
        """SELECT P.stockMinimum, COALESCE(SUM(S.quantiteDisponible), 0) AS total FROM PRODUIT P
           LEFT JOIN STOCK S ON S.idProduit = P.idProduit GROUP BY P.idProduit""") if r["total"] < r["stockminimum"])
    return render_template("stock/index.html", rows=rows, warehouses=warehouses, value=value,
                           by_warehouse=by_warehouse, categories=categories, cat=cat,
                           only_alerts=only_alerts, nb_alerts=nb_alerts)


@bp.route("/mouvements")
def movements():
    kind = request.args.get("type", "")
    product = request.args.get("produit", type=int)
    where, params = [], []
    if kind in ("Entrée", "Sortie"):
        where.append("M.typeMouvement = %s")
        params.append(kind)
    if product:
        where.append("S.idProduit = %s")
        params.append(product)
    rows = query(
        f"""SELECT M.*, P.idProduit, P.nomProduit, E.nomEntrepot
            FROM MOUVEMENT_STOCK M
            JOIN STOCK S ON S.idStock = M.idStock
            JOIN PRODUIT P ON P.idProduit = S.idProduit
            JOIN ENTREPOT E ON E.idEntrepot = S.idEntrepot
            {('WHERE ' + ' AND '.join(where)) if where else ''}
            ORDER BY M.dateMouvement DESC, M.idMouvement DESC LIMIT 200""", params,
    )
    products = query("SELECT idProduit, nomProduit FROM PRODUIT ORDER BY nomProduit")
    warehouses = query("SELECT * FROM ENTREPOT ORDER BY idEntrepot")
    return render_template("stock/mouvements.html", rows=rows, products=products, warehouses=warehouses,
                           kind=kind, product=product)


@bp.route("/ajuster", methods=["POST"])
def adjust():
    f = request.form
    try:
        product_id = to_int(f.get("idProduit"), "Produit")
        sign = -1 if f.get("sens") == "sortie" else 1
        qty = to_int(f.get("quantite"), "Quantité", 1)
        new_qty = adjust_stock(product_id, to_int(f.get("idEntrepot"), "Entrepôt"), sign * qty, f.get("motif"))
        flash(f"Stock ajusté : {new_qty} unité(s) dans cet entrepôt.", "success")
    except BusinessError as err:
        rollback()
        flash(str(err), "error")
    return redirect(request.referrer or url_for("stock.movements"))
