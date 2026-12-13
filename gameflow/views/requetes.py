"""Live showcase of the SELECT queries of step 8, run on the real database.

The SQL is the one of the report, with two PostgreSQL adaptations:
dates are written 'YYYY-MM-DD' instead of #MM/DD/YYYY#, and the columns
of GROUP BY queries are listed explicitly.
"""
from flask import Blueprint, abort, render_template

from ..db import query

bp = Blueprint("requetes", __name__, url_prefix="/requetes")

QUERIES = [
    ("R09", "Le catalogue", "SELECT", """SELECT nomProduit, prixVente
FROM PRODUIT;"""),
    ("R10", "Les précommandes", "WHERE", """SELECT *
FROM COMMANDE
WHERE statutCommande = 'Précommande';"""),
    ("R11", "Produits du plus cher au moins cher", "ORDER BY", """SELECT nomProduit, prixVente
FROM PRODUIT
ORDER BY prixVente DESC;"""),
    ("R12", "Jeux entre 30 et 70 €", "Plusieurs critères", """SELECT nomProduit, prixVente
FROM PRODUIT
WHERE idCategorie = 2 AND prixVente BETWEEN 30 AND 70
ORDER BY prixVente;"""),
    ("R13", "Livraisons arrivées en retard", "WHERE · comparaison de dates", """SELECT idLivraison, idCommande, datePrevue, dateEffective
FROM LIVRAISON
WHERE dateEffective > datePrevue;"""),
    ("R14", "Commandes de novembre non annulées", "Plusieurs critères + tri", """SELECT idCommande, dateCommande, statutCommande, idClient
FROM COMMANDE
WHERE dateCommande BETWEEN '2026-11-01' AND '2026-11-30'
  AND statutCommande <> 'Annulée'
ORDER BY dateCommande DESC;"""),
    ("R15", "Facture d'une commande", "Jointure · 4 tables", """SELECT CLIENT.nomClient, CLIENT.prenomClient, PRODUIT.nomProduit,
       LIGNE_COMMANDE.quantiteCommande, LIGNE_COMMANDE.prixVenteUnitaire,
       LIGNE_COMMANDE.quantiteCommande * LIGNE_COMMANDE.prixVenteUnitaire AS montantLigne
FROM CLIENT, COMMANDE, LIGNE_COMMANDE, PRODUIT
WHERE CLIENT.idClient = COMMANDE.idClient
  AND COMMANDE.idCommande = LIGNE_COMMANDE.idCommande
  AND LIGNE_COMMANDE.idProduit = PRODUIT.idProduit
  AND COMMANDE.idCommande = 28;"""),
    ("R16", "Jeux disponibles sur PlayStation 5", "Jointure · 3 tables", """SELECT PRODUIT.nomProduit
FROM PRODUIT, COMPATIBLE, PLATEFORME
WHERE PRODUIT.idProduit = COMPATIBLE.idProduit
  AND COMPATIBLE.idPlateforme = PLATEFORME.idPlateforme
  AND PLATEFORME.nomPlateforme = 'PlayStation 5'
  AND PRODUIT.idCategorie = 2
ORDER BY PRODUIT.nomProduit;"""),
    ("R16bis", "Jeux PS5 — requête imbriquée", "Sous-requêtes · IN", """SELECT nomProduit
FROM PRODUIT
WHERE idCategorie = 2
  AND idProduit IN (SELECT idProduit
                    FROM COMPATIBLE
                    WHERE idPlateforme IN (SELECT idPlateforme
                                           FROM PLATEFORME
                                           WHERE nomPlateforme = 'PlayStation 5'))
ORDER BY nomProduit;"""),
    ("R17", "Approvisionnements en cours", "Jointure · 4 tables", """SELECT APPROVISIONNEMENT.idApprovisionnement,
       APPROVISIONNEMENT.dateApprovisionnement,
       FOURNISSEUR.nomFournisseur, PRODUIT.nomProduit,
       LIGNE_APPROVISIONNEMENT.quantiteCommande
FROM APPROVISIONNEMENT, FOURNISSEUR, LIGNE_APPROVISIONNEMENT, PRODUIT
WHERE APPROVISIONNEMENT.idFournisseur = FOURNISSEUR.idFournisseur
  AND APPROVISIONNEMENT.idApprovisionnement = LIGNE_APPROVISIONNEMENT.idApprovisionnement
  AND LIGNE_APPROVISIONNEMENT.idProduit = PRODUIT.idProduit
  AND APPROVISIONNEMENT.statutApprovisionnement = 'En cours';"""),
    ("R18", "Chiffre d'affaires par catégorie", "GROUP BY · COUNT · SUM", """SELECT CATEGORIE.nomCategorie, COUNT(*) AS nbLignesVendues,
       SUM(LIGNE_COMMANDE.quantiteCommande * LIGNE_COMMANDE.prixVenteUnitaire) AS chiffreAffaires
FROM CATEGORIE, PRODUIT, LIGNE_COMMANDE, COMMANDE
WHERE CATEGORIE.idCategorie = PRODUIT.idCategorie
  AND PRODUIT.idProduit = LIGNE_COMMANDE.idProduit
  AND LIGNE_COMMANDE.idCommande = COMMANDE.idCommande
  AND COMMANDE.statutCommande <> 'Annulée'
GROUP BY CATEGORIE.nomCategorie
ORDER BY SUM(LIGNE_COMMANDE.quantiteCommande * LIGNE_COMMANDE.prixVenteUnitaire) DESC;"""),
    ("R19", "Alerte de réapprovisionnement", "SUM · HAVING", """SELECT PRODUIT.nomProduit, PRODUIT.stockMinimum,
       SUM(STOCK.quantiteDisponible) AS stockTotal
FROM PRODUIT, STOCK
WHERE PRODUIT.idProduit = STOCK.idProduit
GROUP BY PRODUIT.nomProduit, PRODUIT.stockMinimum
HAVING SUM(STOCK.quantiteDisponible) < PRODUIT.stockMinimum;"""),
    ("R20", "Statistiques de prix par plateforme", "COUNT · AVG · MIN · MAX · HAVING", """SELECT PLATEFORME.nomPlateforme, COUNT(*) AS nbProduits,
       ROUND(AVG(PRODUIT.prixVente), 2) AS prixMoyen,
       MIN(PRODUIT.prixVente) AS prixMin, MAX(PRODUIT.prixVente) AS prixMax
FROM PLATEFORME, COMPATIBLE, PRODUIT
WHERE PLATEFORME.idPlateforme = COMPATIBLE.idPlateforme
  AND COMPATIBLE.idProduit = PRODUIT.idProduit
GROUP BY PLATEFORME.nomPlateforme
HAVING COUNT(*) > 5
ORDER BY COUNT(*) DESC;"""),
]
BY_CODE = {q[0]: q for q in QUERIES}


def run(sql):
    # Read-only showcase: the statements above are fixed SELECTs, never user input
    rows = query(sql)
    columns = list(rows[0].keys()) if rows else []
    return columns, rows


@bp.route("/")
def index():
    return render_template("requetes.html", queries=QUERIES, current=None)


@bp.route("/<code>")
def show(code):
    entry = BY_CODE.get(code)
    if entry is None:
        abort(404)
    columns, rows = run(entry[3])
    return render_template("requetes.html", queries=QUERIES, current=entry, columns=columns, rows=rows)
