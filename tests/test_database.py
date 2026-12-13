"""The PostgreSQL database must match the Access database of the report."""
from decimal import Decimal

from conftest import scalar

TABLE_COUNTS = {
    "CLIENT": 25, "CATEGORIE": 6, "PLATEFORME": 6, "PRODUIT": 41, "COMPATIBLE": 78,
    "COMMANDE": 41, "LIGNE_COMMANDE": 65, "LIVRAISON": 29, "FOURNISSEUR": 3,
    "APPROVISIONNEMENT": 10, "LIGNE_APPROVISIONNEMENT": 43, "ENTREPOT": 2, "STOCK": 53,
    "MOUVEMENT_STOCK": 109,
}


def test_fourteen_tables_and_511_records(db):
    total = 0
    for table, expected in TABLE_COUNTS.items():
        count = scalar(db, f"SELECT COUNT(*) FROM {table}")
        assert count == expected, table
        total += count
    assert total == 511


def test_thirteen_foreign_keys(db):
    fks = scalar(db, """SELECT COUNT(*) FROM information_schema.table_constraints
                        WHERE constraint_type = 'FOREIGN KEY' AND table_name NOT LIKE 'app\\_%'""")
    assert fks == 13


def test_money_converted_from_access(db):
    assert scalar(db, "SELECT prixVente FROM PRODUIT WHERE idProduit = 1") == Decimal("799.99")


def test_stock_equals_movements(db):
    """quantiteDisponible = entries - exits for every stock row (rule of the dataset)."""
    gaps = scalar(db, """SELECT COUNT(*) FROM STOCK S WHERE S.quantiteDisponible <>
        (SELECT COALESCE(SUM(CASE WHEN M.typeMouvement = 'Entrée' THEN M.quantiteMouvement
                                  ELSE -M.quantiteMouvement END), 0)
         FROM MOUVEMENT_STOCK M WHERE M.idStock = S.idStock)""")
    assert gaps == 0


def test_serial_continues_after_imported_ids(db):
    with db.cursor() as cur:
        cur.execute("INSERT INTO CATEGORIE (nomCategorie) VALUES ('Test') RETURNING idCategorie")
        assert cur.fetchone()["idcategorie"] == 7
    db.rollback()
