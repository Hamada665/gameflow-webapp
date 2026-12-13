"""Dashboard: key figures computed live from the database."""
from flask import Blueprint, render_template

from ..db import query

bp = Blueprint("dashboard", __name__)

# Revenue = sum of quantity x unit price actually paid, cancelled orders excluded
REVENUE_SQL = "SUM(LC.quantiteCommande * LC.prixVenteUnitaire)"


@bp.route("/")
def index():
    kpi = query(
        f"""SELECT
              (SELECT {REVENUE_SQL} FROM LIGNE_COMMANDE LC JOIN COMMANDE C ON C.idCommande = LC.idCommande
                 WHERE C.statutCommande <> 'Annulée')                                   AS ca,
              (SELECT COUNT(*) FROM COMMANDE WHERE statutCommande <> 'Annulée')         AS nb_commandes,
              (SELECT COUNT(*) FROM COMMANDE
                 WHERE statutCommande IN ('En préparation', 'Précommande', 'Expédiée'))  AS en_cours,
              (SELECT COUNT(*) FROM CLIENT)                                             AS nb_clients,
              (SELECT COUNT(*) FROM PRODUIT)                                            AS nb_produits,
              (SELECT COALESCE(SUM(quantiteDisponible), 0) FROM STOCK)                  AS unites_stock""",
        one=True,
    )
    kpi["panier"] = (kpi["ca"] / kpi["nb_commandes"]) if kpi["nb_commandes"] else 0

    # Same logic as query R18
    by_category = query(
        f"""SELECT CA.nomCategorie, COUNT(*) AS nb_lignes, {REVENUE_SQL} AS ca
            FROM CATEGORIE CA
            JOIN PRODUIT P ON P.idCategorie = CA.idCategorie
            JOIN LIGNE_COMMANDE LC ON LC.idProduit = P.idProduit
            JOIN COMMANDE C ON C.idCommande = LC.idCommande
            WHERE C.statutCommande <> 'Annulée'
            GROUP BY CA.nomCategorie ORDER BY ca DESC"""
    )
    by_month = query(
        f"""SELECT TO_CHAR(C.dateCommande, 'YYYY-MM') AS mois, {REVENUE_SQL} AS ca, COUNT(DISTINCT C.idCommande) AS nb
            FROM COMMANDE C JOIN LIGNE_COMMANDE LC ON LC.idCommande = C.idCommande
            WHERE C.statutCommande <> 'Annulée'
            GROUP BY mois ORDER BY mois"""
    )
    # Same logic as query R19
    alerts = query(
        """SELECT P.idProduit, P.nomProduit, P.stockMinimum, COALESCE(SUM(S.quantiteDisponible), 0) AS stock_total
           FROM PRODUIT P LEFT JOIN STOCK S ON S.idProduit = P.idProduit
           GROUP BY P.idProduit, P.nomProduit, P.stockMinimum
           HAVING COALESCE(SUM(S.quantiteDisponible), 0) < P.stockMinimum
           ORDER BY stock_total"""
    )
    # Late deliveries: delivered after the planned date (R13) or still on the way past it
    late = query(
        """SELECT L.*, C.idClient, CL.nomClient, CL.prenomClient,
                  CASE WHEN L.dateEffective IS NULL THEN CURRENT_DATE - L.datePrevue
                       ELSE L.dateEffective - L.datePrevue END AS jours_retard
           FROM LIVRAISON L
           JOIN COMMANDE C ON C.idCommande = L.idCommande
           JOIN CLIENT CL ON CL.idClient = C.idClient
           WHERE L.dateEffective > L.datePrevue
              OR (L.dateEffective IS NULL AND L.datePrevue < CURRENT_DATE)
           ORDER BY L.dateEffective IS NOT NULL, L.datePrevue"""
    )
    top_products = query(
        """SELECT P.idProduit, P.nomProduit, P.idCategorie, SUM(LC.quantiteCommande) AS qte,
                  SUM(LC.quantiteCommande * LC.prixVenteUnitaire) AS ca
           FROM PRODUIT P JOIN LIGNE_COMMANDE LC ON LC.idProduit = P.idProduit
           JOIN COMMANDE C ON C.idCommande = LC.idCommande
           WHERE C.statutCommande <> 'Annulée'
           GROUP BY P.idProduit, P.nomProduit, P.idCategorie
           ORDER BY qte DESC, ca DESC LIMIT 5"""
    )
    recent = query(
        f"""SELECT C.idCommande, C.dateCommande, C.statutCommande, CL.nomClient, CL.prenomClient,
                   {REVENUE_SQL} AS total
            FROM COMMANDE C JOIN CLIENT CL ON CL.idClient = C.idClient
            JOIN LIGNE_COMMANDE LC ON LC.idCommande = C.idCommande
            GROUP BY C.idCommande, CL.nomClient, CL.prenomClient
            ORDER BY C.dateCommande DESC, C.idCommande DESC LIMIT 6"""
    )
    max_cat = max((r["ca"] for r in by_category), default=1)
    max_month = max((r["ca"] for r in by_month), default=1)
    return render_template(
        "dashboard.html", kpi=kpi, by_category=by_category, by_month=by_month, alerts=alerts,
        late=late, top_products=top_products, recent=recent, max_cat=max_cat, max_month=max_month,
    )
