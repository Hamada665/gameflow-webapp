"""Business scenarios run through the web interface, checked in the database."""
from decimal import Decimal

from conftest import scalar


def test_every_page_renders(admin):
    pages = ["/", "/clients/", "/clients/1", "/produits/", "/produits/31", "/produits/compatibilites",
             "/commandes/", "/commandes/28", "/commandes/nouvelle", "/stock/", "/stock/mouvements",
             "/logistique/livraisons", "/logistique/fournisseurs", "/logistique/approvisionnements",
             "/logistique/approvisionnements/9", "/requetes/", "/requetes/R16bis"]
    for page in pages:
        assert admin.get(page).status_code == 200, page


# ---------------------------------------------------------------- clients
def test_create_client(admin, db):
    resp = admin.post("/clients/nouveau", data={
        "nomClient": "Lemaire", "prenomClient": "Clara", "emailClient": "clara.lemaire@example.com",
        "telephoneClient": "06 39 98 00 26", "adresseClient": "9 rue des Trois Cailloux, 80000 Amiens"})
    assert resp.status_code == 302
    assert scalar(db, "SELECT idClient FROM CLIENT WHERE nomClient = 'Lemaire'") == 26  # as in R03


def test_duplicate_email_is_refused(admin, db):
    admin.post("/clients/nouveau", data={
        "nomClient": "Copie", "prenomClient": "Lucas", "emailClient": "lucas.martin@example.org"})
    assert scalar(db, "SELECT COUNT(*) FROM CLIENT") == 25


def test_client_with_orders_cannot_be_deleted(admin, db):
    """Same behaviour as R21: referential integrity protects client 3."""
    resp = admin.post("/clients/3/supprimer", headers={"Referer": "/clients/3"})
    assert resp.status_code == 302
    assert scalar(db, "SELECT COUNT(*) FROM CLIENT WHERE idClient = 3") == 1


# ---------------------------------------------------------------- products
def test_create_product_with_platforms(admin, db):
    admin.post("/produits/nouveau", data={
        "nomProduit": "Astro Bot", "prixVente": "59,99", "poidsProduit": "0.1", "stockMinimum": "5",
        "idCategorie": "2", "plateformes": ["1"]})
    pid = scalar(db, "SELECT idProduit FROM PRODUIT WHERE nomProduit = 'Astro Bot'")
    assert pid == 42
    assert scalar(db, "SELECT prixVente FROM PRODUIT WHERE idProduit = 42") == Decimal("59.99")
    assert scalar(db, "SELECT COUNT(*) FROM COMPATIBLE WHERE idProduit = 42") == 1


def test_product_needs_a_platform(admin, db):
    admin.post("/produits/nouveau", data={"nomProduit": "Sans plateforme", "prixVente": "10", "idCategorie": "6"})
    assert scalar(db, "SELECT COUNT(*) FROM PRODUIT") == 41


def test_sprite_image_is_served(admin):
    resp = admin.get("/produits/8/image")
    assert resp.status_code == 200
    assert resp.mimetype == "image/svg+xml"


# ---------------------------------------------------------------- orders
def _new_order(admin, product_id, qty, price="79.99", client="1"):
    return admin.post("/commandes/nouvelle", data={
        "idClient": client, "dateCommande": "2026-12-01", "statutCommande": "En préparation",
        "idProduit": [str(product_id)], "quantite": [str(qty)], "prix": [price]})


def test_create_order_with_lines(admin, db):
    _new_order(admin, 8, 2)
    assert scalar(db, "SELECT MAX(idCommande) FROM COMMANDE") == 42
    total = scalar(db, "SELECT SUM(quantiteCommande * prixVenteUnitaire) FROM LIGNE_COMMANDE WHERE idCommande = 42")
    assert total == Decimal("159.98")


def test_order_without_lines_is_refused(admin, db):
    admin.post("/commandes/nouvelle", data={"idClient": "1", "dateCommande": "2026-12-01",
                                            "statutCommande": "En préparation"})
    assert scalar(db, "SELECT COUNT(*) FROM COMMANDE") == 41


def test_ship_order_updates_stock_and_creates_delivery(admin, db):
    _new_order(admin, 8, 2)
    before = scalar(db, "SELECT quantiteDisponible FROM STOCK WHERE idProduit = 8 AND idEntrepot = 1")
    admin.post("/commandes/42/expedier", data={"idEntrepot": "1", "date": "2026-12-02"})
    after = scalar(db, "SELECT quantiteDisponible FROM STOCK WHERE idProduit = 8 AND idEntrepot = 1")
    assert after == before - 2
    assert scalar(db, "SELECT statutCommande FROM COMMANDE WHERE idCommande = 42") == "Expédiée"
    assert scalar(db, "SELECT datePrevue::text FROM LIVRAISON WHERE idCommande = 42") == "2026-12-04"
    assert scalar(db, "SELECT COUNT(*) FROM MOUVEMENT_STOCK WHERE motifMouvement = 'Expédition commande n°42'") == 1


def test_ship_without_enough_stock_changes_nothing(admin, db):
    _new_order(admin, 8, 9999)
    movements = scalar(db, "SELECT COUNT(*) FROM MOUVEMENT_STOCK")
    admin.post("/commandes/42/expedier", data={"idEntrepot": "1", "date": "2026-12-02"})
    assert scalar(db, "SELECT statutCommande FROM COMMANDE WHERE idCommande = 42") == "En préparation"
    assert scalar(db, "SELECT COUNT(*) FROM MOUVEMENT_STOCK") == movements
    assert scalar(db, "SELECT COUNT(*) FROM LIVRAISON WHERE idCommande = 42") == 0


def test_deliver_order(admin, db):
    admin.post("/commandes/28/livrer", data={"date": "2026-11-27"})
    assert scalar(db, "SELECT statutCommande FROM COMMANDE WHERE idCommande = 28") == "Livrée"
    assert scalar(db, "SELECT statutLivraison FROM LIVRAISON WHERE idCommande = 28") == "Livrée"


def test_delivered_order_cannot_be_cancelled(admin, db):
    admin.post("/commandes/1/annuler")
    assert scalar(db, "SELECT statutCommande FROM COMMANDE WHERE idCommande = 1") == "Livrée"


# ---------------------------------------------------------------- supplies & stock
def test_partial_then_full_reception(admin, db):
    """Supply 10 (PS5 Pro + DualSense Edge) is 'En cours': receive it in two steps."""
    lines = {r: scalar(db, "SELECT quantiteCommande FROM LIGNE_APPROVISIONNEMENT "
                           "WHERE idApprovisionnement = 10 AND idProduit = %s", (r,)) for r in (1, 31)}
    stock_31 = scalar(db, "SELECT COALESCE(SUM(quantiteDisponible), 0) FROM STOCK WHERE idProduit = 31")
    admin.post("/logistique/approvisionnements/10/reception",
               data={"idEntrepot": "1", "date": "2026-12-05", "recu_1": "0", "recu_31": str(lines[31])})
    assert scalar(db, "SELECT statutApprovisionnement FROM APPROVISIONNEMENT WHERE idApprovisionnement = 10") \
        == "Partiellement reçu"
    assert scalar(db, "SELECT SUM(quantiteDisponible) FROM STOCK WHERE idProduit = 31") == stock_31 + lines[31]
    admin.post("/logistique/approvisionnements/10/reception",
               data={"idEntrepot": "2", "date": "2026-12-06", "recu_1": str(lines[1])})
    assert scalar(db, "SELECT statutApprovisionnement FROM APPROVISIONNEMENT WHERE idApprovisionnement = 10") == "Reçu"


def test_over_reception_is_refused(admin, db):
    admin.post("/logistique/approvisionnements/10/reception",
               data={"idEntrepot": "1", "date": "2026-12-05", "recu_31": "999"})
    assert scalar(db, "SELECT statutApprovisionnement FROM APPROVISIONNEMENT WHERE idApprovisionnement = 10") \
        == "En cours"


def test_stock_alert_disappears_after_reception(admin):
    """R19 lists the DualSense Edge; once supply 10 arrives the alert is gone."""
    assert "DualSense Edge" in admin.get("/requetes/R19").get_data(as_text=True)
    admin.post("/logistique/approvisionnements/10/reception",
               data={"idEntrepot": "1", "date": "2026-12-05", "recu_31": "10", "recu_1": "0"})
    assert "DualSense Edge" not in admin.get("/requetes/R19").get_data(as_text=True)


def test_manual_adjustment_cannot_go_negative(admin, db):
    before = scalar(db, "SELECT COUNT(*) FROM MOUVEMENT_STOCK")
    admin.post("/stock/ajuster", data={"idProduit": "8", "idEntrepot": "1", "sens": "sortie",
                                       "quantite": "100000", "motif": "Casse"})
    assert scalar(db, "SELECT COUNT(*) FROM MOUVEMENT_STOCK") == before


# ---------------------------------------------------------------- report queries
def test_report_queries_give_the_report_results(admin):
    r13 = admin.get("/requetes/R13").get_data(as_text=True)
    assert "3 ligne(s)" in r13
    r15 = admin.get("/requetes/R15").get_data(as_text=True)
    assert "Vincent" in r15 and "799,99" in r15
    r18 = admin.get("/requetes/R18").get_data(as_text=True)
    assert "5 089,91" in r18
    assert "14 ligne(s)" in admin.get("/requetes/R16").get_data(as_text=True)
    assert "14 ligne(s)" in admin.get("/requetes/R16bis").get_data(as_text=True)
    assert "5 ligne(s)" in admin.get("/requetes/R20").get_data(as_text=True)


def test_image_cache_returns_304(admin):
    first = admin.get("/produits/8/image")
    etag = first.headers["ETag"]
    again = admin.get("/produits/8/image", headers={"If-None-Match": etag})
    assert again.status_code == 304


def test_ship_options_show_stock_per_warehouse(admin):
    _new_order(admin, 8, 2)
    html = admin.get("/commandes/42").get_data(as_text=True)
    assert "stock suffisant" in html
