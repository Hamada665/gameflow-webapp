"""Logistics: deliveries, suppliers and supplies (purchase orders)."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import commit, execute, query, rollback
from ..services import (BusinessError, create_supply, parse_lines, receive_supply, require,
                        to_date, to_int)

bp = Blueprint("logistique", __name__, url_prefix="/logistique")


# ---------------------------------------------------------------- deliveries
@bp.route("/livraisons")
def deliveries():
    view = request.args.get("vue", "")
    rows = query(
        """SELECT L.*, CL.idClient, CL.nomClient, CL.prenomClient, C.statutCommande,
                  CASE WHEN L.dateEffective IS NOT NULL THEN L.dateEffective - L.datePrevue
                       WHEN L.datePrevue < CURRENT_DATE THEN CURRENT_DATE - L.datePrevue
                       ELSE 0 END AS retard,
                  L.dateEffective IS NULL AS en_cours
           FROM LIVRAISON L JOIN COMMANDE C ON C.idCommande = L.idCommande
           JOIN CLIENT CL ON CL.idClient = C.idClient
           ORDER BY L.dateExpedition DESC, L.idLivraison DESC"""
    )
    stats = {
        "total": len(rows),
        "en_cours": sum(1 for r in rows if r["en_cours"]),
        "retard": sum(1 for r in rows if r["retard"] > 0),
        "a_l_heure": sum(1 for r in rows if not r["en_cours"] and r["retard"] <= 0),
    }
    if view == "retard":
        rows = [r for r in rows if r["retard"] > 0]
    elif view == "en_cours":
        rows = [r for r in rows if r["en_cours"]]
    return render_template("logistique/livraisons.html", rows=rows, stats=stats, view=view)


# ---------------------------------------------------------------- suppliers
def _supplier_values():
    f = request.form
    return (
        require(f.get("nomFournisseur"), "Le nom"),
        (f.get("emailFournisseur") or "").strip() or None,
        (f.get("telephoneFournisseur") or "").strip() or None,
        (f.get("adresseFournisseur") or "").strip() or None,
    )


@bp.route("/fournisseurs")
def suppliers():
    rows = query(
        """SELECT F.*, COUNT(DISTINCT A.idApprovisionnement) AS nb_appro,
                  COALESCE(SUM(LA.quantiteRecue * LA.prixAchatUnitaire), 0) AS montant_recu
           FROM FOURNISSEUR F
           LEFT JOIN APPROVISIONNEMENT A ON A.idFournisseur = F.idFournisseur
           LEFT JOIN LIGNE_APPROVISIONNEMENT LA ON LA.idApprovisionnement = A.idApprovisionnement
           GROUP BY F.idFournisseur ORDER BY F.nomFournisseur"""
    )
    return render_template("logistique/fournisseurs.html", rows=rows)


@bp.route("/fournisseurs/nouveau", methods=["GET", "POST"])
@bp.route("/fournisseurs/<int:supplier_id>/modifier", methods=["GET", "POST"])
def supplier_form(supplier_id=None):
    supplier = {}
    if supplier_id:
        supplier = query("SELECT * FROM FOURNISSEUR WHERE idFournisseur = %s", (supplier_id,), one=True)
        if supplier is None:
            abort(404)
    if request.method == "POST":
        try:
            if supplier_id:
                execute("""UPDATE FOURNISSEUR SET nomFournisseur = %s, emailFournisseur = %s,
                           telephoneFournisseur = %s, adresseFournisseur = %s WHERE idFournisseur = %s""",
                        (*_supplier_values(), supplier_id))
            else:
                execute("""INSERT INTO FOURNISSEUR (nomFournisseur, emailFournisseur, telephoneFournisseur,
                           adresseFournisseur) VALUES (%s, %s, %s, %s)""", _supplier_values())
            commit()
            flash("Fournisseur enregistré.", "success")
            return redirect(url_for("logistique.suppliers"))
        except BusinessError as err:
            rollback()
            flash(str(err), "error")
            supplier = request.form
    return render_template("logistique/fournisseur_form.html", s=supplier, supplier_id=supplier_id)


@bp.route("/fournisseurs/<int:supplier_id>/supprimer", methods=["POST"])
def supplier_delete(supplier_id):
    execute("DELETE FROM FOURNISSEUR WHERE idFournisseur = %s", (supplier_id,))
    commit()
    flash("Fournisseur supprimé.", "success")
    return redirect(url_for("logistique.suppliers"))


# ---------------------------------------------------------------- supplies
@bp.route("/approvisionnements")
def supplies():
    status = request.args.get("statut", "")
    rows = query(
        """SELECT A.*, F.nomFournisseur, COUNT(LA.idProduit) AS nb_lignes,
                  SUM(LA.quantiteCommande) AS qte_cmd, SUM(LA.quantiteRecue) AS qte_recue,
                  SUM(LA.quantiteCommande * LA.prixAchatUnitaire) AS montant
           FROM APPROVISIONNEMENT A JOIN FOURNISSEUR F ON F.idFournisseur = A.idFournisseur
           LEFT JOIN LIGNE_APPROVISIONNEMENT LA ON LA.idApprovisionnement = A.idApprovisionnement
           WHERE (%s = '' OR A.statutApprovisionnement = %s)
           GROUP BY A.idApprovisionnement, F.nomFournisseur
           ORDER BY A.dateApprovisionnement DESC""", (status, status),
    )
    return render_template("logistique/approvisionnements.html", rows=rows, status=status)


@bp.route("/approvisionnements/<int:supply_id>")
def supply_detail(supply_id):
    supply = query(
        """SELECT A.*, F.* FROM APPROVISIONNEMENT A JOIN FOURNISSEUR F ON F.idFournisseur = A.idFournisseur
           WHERE A.idApprovisionnement = %s""", (supply_id,), one=True,
    )
    if supply is None:
        abort(404)
    lines = query(
        """SELECT LA.*, P.nomProduit, P.idCategorie, P.prixVente,
                  LA.quantiteCommande * LA.prixAchatUnitaire AS montant
           FROM LIGNE_APPROVISIONNEMENT LA JOIN PRODUIT P ON P.idProduit = LA.idProduit
           WHERE LA.idApprovisionnement = %s ORDER BY P.nomProduit""", (supply_id,),
    )
    warehouses = query("SELECT * FROM ENTREPOT ORDER BY idEntrepot")
    total = sum(l["montant"] for l in lines)
    return render_template("logistique/approvisionnement_detail.html", a=supply, lines=lines,
                           warehouses=warehouses, total=total, default_date=date.today().isoformat())


@bp.route("/approvisionnements/nouveau", methods=["GET", "POST"])
def supply_create():
    suppliers = query("SELECT * FROM FOURNISSEUR ORDER BY nomFournisseur")
    products = query("SELECT idProduit, nomProduit, prixVente FROM PRODUIT ORDER BY nomProduit")
    if request.method == "POST":
        f = request.form
        try:
            lines = parse_lines(f.getlist("idProduit"), f.getlist("quantite"), f.getlist("prix"), "Prix d'achat")
            supply_id = create_supply(to_int(f.get("idFournisseur"), "Fournisseur"),
                                      to_date(f.get("date"), "Date"), lines)
            flash(f"Approvisionnement n°{supply_id} créé.", "success")
            return redirect(url_for("logistique.supply_detail", supply_id=supply_id))
        except BusinessError as err:
            rollback()
            flash(str(err), "error")
    return render_template("logistique/approvisionnement_form.html", suppliers=suppliers, products=products,
                           default_date=date.today().isoformat())


@bp.route("/approvisionnements/<int:supply_id>/reception", methods=["POST"])
def supply_receive(supply_id):
    f = request.form
    try:
        received = {}
        for key, value in f.items():
            if key.startswith("recu_") and value.strip():
                received[int(key[5:])] = to_int(value, "Quantité reçue", 0)
        status = receive_supply(supply_id, received, to_int(f.get("idEntrepot"), "Entrepôt"),
                                to_date(f.get("date"), "Date"))
        flash(f"Réception enregistrée : stock mis à jour, statut « {status} ».", "success")
    except BusinessError as err:
        rollback()
        flash(str(err), "error")
    return redirect(url_for("logistique.supply_detail", supply_id=supply_id))
